"""
Star Locator: from a photo of the night sky to a location on a map.

  1. Pick an image. PNG and JPEG are used as is; HEIC/HEIF is converted to PNG.
  2. star_enhance.py isolates the stars.
  3. image Submission v.2.py uploads the enhanced image to Astrometry.net.
  4. Calibration check.py reports the solved sky position (RA/Dec).
  5. Math.py turns RA/Dec and the photo's UTC time into latitude/longitude.
  6. location_map.py draws the map.

Each run gets its own folder in results/ holding the enhanced image,
location_details.txt and location_map.png. The original photo is not changed.

The location assumes the CENTER of the photo is straight overhead (the zenith).

Setup:  pip install requests pillow pillow-heif numpy matplotlib cartopy tzdata
Run:    python star_locator.py
        python star_locator.py --job-id 12345   (reuse a finished upload of this photo)

The API key is read from the API_KEY line in image Submission v.2.py.
"""

import argparse
import importlib.util
import re
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tkinter import Tk, filedialog
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
READY_TYPES = {".png", ".jpg", ".jpeg"}
HEIC_TYPES = {".heic", ".heif"}
SOLVE_TIMEOUT = 900  # seconds to wait for Astrometry.net to solve the image
ZONES = {
    "1": ("UTC", "UTC"),
    "2": ("Eastern", "America/New_York"),
    "3": ("Central", "America/Chicago"),
    "4": ("Mountain", "America/Denver"),
    "5": ("Arizona (no daylight saving)", "America/Phoenix"),
    "6": ("Pacific", "America/Los_Angeles"),
    "7": ("Alaska", "America/Anchorage"),
    "8": ("Hawaii", "Pacific/Honolulu"),
}


def load_script(filename):
    """Import a script by path (needed because some file names contain spaces)."""
    name = "locator_" + re.sub(r"\W", "_", Path(filename).stem)
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pick_image():
    root = Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askopenfilename(
        parent=root,
        title="Choose a night sky photo",
        filetypes=[("Photos", "*.png *.jpg *.jpeg *.heic *.heif"), ("All files", "*.*")],
    )
    root.destroy()
    return Path(path) if path else None


def prepare_image(source, folder):
    """Copy the photo into the results folder as an upright PNG or JPEG."""
    copy = folder / source.name
    shutil.copy2(source, copy)

    if source.suffix.lower() in HEIC_TYPES:
        print("HEIC photo: converting to PNG...")
        png = load_script("heic_to_png/heic_to_png_converter.py").heic_to_png(copy)
        copy.unlink()  # only the copy; the original stays where it was
        return png

    print("PNG/JPEG photo: no conversion needed.")
    with Image.open(copy) as img:
        if img.getexif().get(0x0112, 1) == 1:
            return copy
        upright = ImageOps.exif_transpose(img)
        out = copy.with_name(copy.stem + "_upright.png")
        upright.save(out)
    copy.unlink()
    return out


def enhance(image, folder):
    enhancer = load_script("star photo processing/star_enhance.py")
    gray = enhancer.to_grayscale(enhancer.load_image(image))
    stars, count = enhancer.isolate_stars(gray)
    if count == 0:
        raise RuntimeError("No stars were found in this photo.")
    return enhancer.save_image(stars, folder / image.name), count


def photo_time(path):
    """Return (UTC time, where it came from), or (None, None) if unknown."""
    # OneDrive names iPhone photos by UTC time: 20261116_074343010_iOS
    match = re.match(r"(\d{8}_\d{6})\d{3}_iOS", path.stem)
    if match:
        try:
            when = datetime.strptime(match[1], "%Y%m%d_%H%M%S")
            return when.replace(tzinfo=timezone.utc), "file name"
        except ValueError:
            pass

    if path.suffix.lower() in HEIC_TYPES:
        from pillow_heif import register_heif_opener
        register_heif_opener()
    with Image.open(path) as img:
        exif = img.getexif().get_ifd(0x8769)
    taken, offset = exif.get(0x9003), exif.get(0x9011)  # local time, UTC offset
    if taken and offset:
        try:
            local = datetime.strptime(f"{taken} {offset}", "%Y:%m:%d %H:%M:%S %z")
            return local.astimezone(timezone.utc), "photo metadata"
        except ValueError:
            pass
    return None, None


def local_photo_time(path):
    """Return the camera's local time when the photo has no time zone, else None."""
    with Image.open(path) as img:
        taken = img.getexif().get_ifd(0x8769).get(0x9003)
    try:
        return datetime.strptime(taken, "%Y:%m:%d %H:%M:%S") if taken else None
    except ValueError:
        return None


def parse_zone(text):
    """Turn a menu number, zone name or UTC offset into a time zone, or None."""
    text = text.strip()
    if text in ZONES:
        return ZoneInfo(ZONES[text][1])
    if text.upper() in ("UTC", "GMT", "Z"):
        return timezone.utc
    match = re.fullmatch(r"(?:UTC|GMT)?([+-])(\d{1,2})(?::?([0-5]\d))?", text, re.IGNORECASE)
    if match:
        offset = timedelta(hours=int(match[2]), minutes=int(match[3] or 0))
        if offset > timedelta(hours=14):
            return None
        return timezone(-offset if match[1] == "-" else offset)
    if "/" in text:
        try:
            return ZoneInfo(text)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            pass
    return None


def ask_zone():
    print("\nWhat time zone is that time in?")
    for number, (label, _) in ZONES.items():
        print(f"  {number}. {label}")
    print("Or type an offset like -07:00, or a name like Europe/London.")
    while True:
        zone = parse_zone(input("Time zone: "))
        if zone is not None:
            return zone
        print("Not recognized. Try a menu number, -07:00, or Europe/London.")


def to_utc(local, zone):
    """Convert a local time to UTC. Daylight saving is handled by the zone."""
    early = local.replace(tzinfo=zone, fold=0)
    late = local.replace(tzinfo=zone, fold=1)
    if early.utcoffset() != late.utcoffset():
        # The clocks changed around this time
        back = early.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
        if back != local:
            raise ValueError("That time was skipped when the clocks moved forward.")
        print("That time happened twice because the clocks moved back.")
        answer = ""
        while answer not in ("1", "2"):
            answer = input("Was it the first or second time? (1/2): ").strip()
        early = early if answer == "1" else late
    return early.astimezone(timezone.utc)


def get_time(path):
    """Return the photo's own time in UTC. Only asks for a time zone if the photo has none."""
    utc, source = photo_time(path)
    if utc:
        print(f"\nPhoto time from {source}: {utc:%Y-%m-%d %H:%M:%S} UTC")
        return utc
    local = local_photo_time(path)
    if local is None:
        raise RuntimeError(
            "This photo does not contain the time it was taken. Use the original photo "
            "file, not a screenshot or a copy sent through an app.")
    print(f"\nPhoto time (no time zone saved): {local:%Y-%m-%d %H:%M:%S}")
    utc = to_utc(local, ask_zone())
    print(f"UTC time: {utc:%Y-%m-%d %H:%M:%S}")
    return utc


def read_api_key():
    """Read the API_KEY = "..." line from image Submission v.2.py."""
    text = (HERE / "image Submission v.2.py").read_text(encoding="utf-8-sig")
    match = re.search(r"^\s*API_KEY\s*=\s*[\"']([^\"']+)[\"']", text, re.MULTILINE)
    if not match:
        raise RuntimeError("No API_KEY was found in image Submission v.2.py.")
    return match[1].strip()


def photo_scale(path):
    """Arcsec/pixel from the photo's own lens data, or None to use v.2's iPhone 17 value."""
    with Image.open(path) as img:
        focal = img.getexif().get_ifd(0x8769).get(0xA405)  # 35mm-equivalent focal length
        diagonal = (img.width ** 2 + img.height ** 2) ** 0.5
    return 206265 * 43.2666 / (focal * diagonal) if focal else None


def submit(submission, enhanced):
    key = read_api_key()
    print("\nDISCLAIMER: the enhanced image will be publicly visible on Astrometry.net.")

    job_id, sub_id = submission.upload_to_astrometry(str(enhanced), key)
    if job_id is None:
        raise RuntimeError(
            f"No job ID yet for submission {sub_id}. Look it up at "
            f"https://nova.astrometry.net/status/{sub_id} and rerun with --job-id.")
    return job_id


def get_calibration(submission, job_id):
    """Wait for the job to finish, show the calibration check, return RA and Dec."""
    print("\nWaiting for Astrometry.net to solve the image...")
    deadline = time.monotonic() + SOLVE_TIMEOUT
    while True:
        try:
            status = submission.check_job(job_id).get("status")
        except (requests.ConnectionError, requests.Timeout):
            status = "connection problem, retrying"
        if status == "success":
            break
        if status == "failure":
            raise RuntimeError(f"Astrometry.net could not solve the image (job {job_id}).")
        if time.monotonic() > deadline:
            raise RuntimeError(f"Still not solved. Try later with: --job-id {job_id}")
        print(f"  status: {status}")
        time.sleep(5)

    checker = load_script("Calibration check.py")
    checker.check_calibration(job_id)  # prints the report but does not return it
    response = requests.get(f"{checker.BASE_URL}/jobs/{job_id}/calibration/", timeout=30)
    response.raise_for_status()
    data = response.json()
    if "ra" not in data or "dec" not in data:
        raise RuntimeError(f"No calibration data was returned for job {job_id}.")
    return data["ra"], data["dec"]


def compute_location(when, ra, dec):
    zenith = load_script("Math.py")
    jd = zenith.calculate_julian_date(
        when.year, when.month, when.day, when.hour, when.minute, when.second)
    gmst = zenith.calculate_gmst(jd)
    return {
        "jd": jd,
        "centuries": zenith.calculate_julian_centuries(jd),
        "gmst": gmst,
        "lat": zenith.calculate_latitude(dec),
        "lon": zenith.calculate_longitude(ra, gmst),
    }


def draw_map(loc, output, tilt=None):
    mapper = load_script("location_map.py")
    mapper.JULIAN_DATE = loc["jd"]
    mapper.JULIAN_CENTURIES = loc["centuries"]
    mapper.GMST_DEG = loc["gmst"]
    mapper.LATITUDE = loc["lat"]
    mapper.LONGITUDE = loc["lon"]
    mapper.OUTPUT_FILE = str(output)
    if tilt is not None:
        mapper.MAX_TILT_DEG = tilt
    mapper.make_map()


def run(job_id=None, tilt=None):
    source = pick_image()
    if source is None:
        print("No image selected.")
        return
    if source.suffix.lower() not in READY_TYPES | HEIC_TYPES:
        raise RuntimeError("Please choose a PNG, JPEG or HEIC photo.")

    when = get_time(source)
    folder = RESULTS / f"{source.stem}_{datetime.now():%Y%m%d_%H%M%S_%f}"
    folder.mkdir(parents=True)

    image = prepare_image(source, folder)
    print("Enhancing stars (large photos can take a few minutes)...")
    enhanced, count = enhance(image, folder)
    print(f"Found {count} stars. Saved {enhanced}")

    submission = load_script("image Submission v.2.py")
    scale = photo_scale(source)
    if scale:
        print(f"Image scale from this photo's lens: {scale:.1f} arcsec/pixel")
        submission.calculate_image_scale = lambda path: scale
    if job_id is None:
        job_id = submit(submission, enhanced)
    ra, dec = get_calibration(submission, job_id)

    loc = compute_location(when, ra, dec)
    details = "\n".join([
        f"Photo:            {source.name}",
        f"Stars found:      {count}",
        f"Astrometry job:   {job_id}",
        f"UTC time:         {when:%Y-%m-%d %H:%M:%S}",
        f"Right ascension:  {ra} degrees",
        f"Declination:      {dec} degrees",
        f"Julian Date:      {loc['jd']}",
        f"Julian Centuries: {loc['centuries']}",
        f"GMST:             {loc['gmst']} degrees",
        f"Latitude:         {loc['lat']} degrees",
        f"Longitude:        {loc['lon']} degrees",
    ])
    (folder / "location_details.txt").write_text(details + "\n", encoding="utf-8")

    print(f"\n===== LOCATION DETAILS =====\n{details}\n")
    print(f"All results are in {folder}")
    with Image.open(enhanced) as img:
        img.show()
    draw_map(loc, folder / "location_map.png", tilt)


def main():
    parser = argparse.ArgumentParser(description="Find a location from a night sky photo.")
    parser.add_argument("--job-id", type=int,
                        help="use an existing Astrometry.net job instead of uploading")
    parser.add_argument("--tilt", type=float,
                        help="possible camera tilt in degrees; sets the circle size (default 2.5)")
    args = parser.parse_args()
    if args.tilt is not None and not 0 < args.tilt <= 45:
        parser.error("--tilt must be more than 0 and at most 45")
    try:
        run(args.job_id, args.tilt)
    except (RuntimeError, OSError, ValueError) as error:
        sys.exit(f"\nStopped: {error}")


if __name__ == "__main__":
    main()
