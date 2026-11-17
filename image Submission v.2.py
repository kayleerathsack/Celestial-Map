
import requests
import json
import os
import time
import math
from PIL import Image, ImageOps


BASE_URL = "https://nova.astrometry.net/api"


def calculate_image_scale(image_path):
    """
    Estimate arcseconds per pixel using iPhone 17
    main camera specifications.
    """

    # iPhone 17 main camera specifications
    focal_length_35mm = 26.0
    full_frame_diagonal_mm = 43.2666

    with Image.open(image_path) as img:
        img = ImageOps.exif_transpose(img)
        width, height = img.size

    diagonal_pixels = math.hypot(width, height)

    scale = (
        206265 * full_frame_diagonal_mm
        / (focal_length_35mm * diagonal_pixels)
    )

    return scale


def upload_to_astrometry(image_path, api_key, timeout=600):

    if not os.path.isfile(image_path):
        raise FileNotFoundError(image_path)

    # Support JPEG and PNG
    extension = os.path.splitext(image_path)[1].lower()

    mime_types = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png"
    }

    if extension not in mime_types:
        raise ValueError("Please provide a JPEG or PNG image.")

    mime_type = mime_types[extension]

    # =====================================
    # STEP 1: CALCULATE IMAGE SCALE
    # =====================================

    print("Calculating image scale...")

    scale_estimate = calculate_image_scale(image_path)

    print(
        "Estimated scale:",
        round(scale_estimate, 2),
        "arcsec/pixel"
    )

    # =====================================
    # STEP 2: LOGIN
    # =====================================

    print("\nLogging into Astrometry.net...")

    login_response = requests.post(
        f"{BASE_URL}/login",
        data={
            "request-json": json.dumps({
                "apikey": api_key
            })
        },
        timeout=30
    )

    login_response.raise_for_status()

    login_data = login_response.json()

    if login_data.get("status") != "success":
        raise RuntimeError(f"Login failed: {login_data}")

    session = login_data["session"]

    print("Login successful!")

    # =====================================
    # STEP 3: UPLOAD SETTINGS
    # =====================================

    upload_data = {
        "session": session,

        # Public visibility
        "publicly_visible": "y",

        # Licensing
        "allow_commercial_use": "n",
        "allow_modifications": "n",

        # Image scale
        "scale_type": "ev",
        "scale_units": "arcsecperpix",
        "scale_est": scale_estimate,
        "scale_err": 30,

        # Reduce processing workload
        "downsample_factor": 2
    }

    # =====================================
    # STEP 4: UPLOAD IMAGE
    # =====================================

    print("\nUploading image...")

    with open(image_path, "rb") as image_file:

        upload_response = requests.post(
            f"{BASE_URL}/upload",

            data={
                "request-json": json.dumps(upload_data)
            },

            files={
                "file": (
                    os.path.basename(image_path),
                    image_file,
                    mime_type
                )
            },

            timeout=120
        )

    upload_response.raise_for_status()

    result = upload_response.json()

    if result.get("status") != "success":
        raise RuntimeError(f"Upload failed: {result}")

    subid = result["subid"]

    print("\nUpload successful!")
    print("Submission ID:", subid)

    # =====================================
    # STEP 5: WAIT FOR JOB ID
    # =====================================

    print("\nWaiting for job ID...")

    start_time = time.time()

    while time.time() - start_time < timeout:

        response = requests.get(
            f"{BASE_URL}/submissions/{subid}",
            timeout=30
        )

        response.raise_for_status()

        data = response.json()

        jobs = data.get("jobs") or []

        jobid = next(
            (job for job in jobs if job is not None),
            None
        )

        if jobid is not None:

            print("\nJob ID assigned:", jobid)

            return jobid, subid

        print("Still waiting for job ID...")

        time.sleep(5)

    print("\nTimed out waiting for job ID.")
    print("You can check the submission later.")

    return None, subid


# =====================================
# STEP 6: CHECK SUBMISSION LATER
# =====================================

def check_submission(subid):

    response = requests.get(
        f"{BASE_URL}/submissions/{subid}",
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    jobs = data.get("jobs") or []

    jobid = next(
        (job for job in jobs if job is not None),
        None
    )

    return {
        "subid": subid,
        "jobid": jobid,
        "jobs": jobs
    }


# =====================================
# STEP 7: CHECK JOB STATUS
# =====================================

def check_job(jobid):

    response = requests.get(
        f"{BASE_URL}/jobs/{jobid}",
        timeout=30
    )

    response.raise_for_status()

    return response.json()


# =====================================
# MAIN PROGRAM
# =====================================

if __name__ == "__main__":

    API_KEY = "vxoktrjhlmxvuwlk"

    IMAGE_PATH = r"C:\Users\kocol\.vscode\MCEN 1030 project\20261116_074343010_iOS_stars.png"

    jobid, subid = upload_to_astrometry(
        IMAGE_PATH,
        API_KEY
    )

    print("\n========== RESULTS ==========")

    print("Submission ID:", subid)
    print("Job ID:", jobid)

    if jobid is not None:

        print("\nChecking job status...")

        status = check_job(jobid)

        print("Job status:", status.get("status"))

    else:

        print("\nYou can check again later using:")
        print(f"check_submission({subid})")
