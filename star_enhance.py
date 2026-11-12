"""
Isolate the stars in an astronomy image and save the result as a new PNG
named <original name>_stars.png in the same folder as the original.

How it finds stars (instead of just "bright areas"):
  1. Grayscale     - remove color, keep brightness.
  2. Top-hat       - subtract the local background, which removes anything
                     wider than a star (sky glow, gradients, nebulae, Milky Way).
  3. Noise cutoff  - keep only pixels that are many times brighter than the
                     image's random noise (measured in "sigma").
  4. Speck filter  - drop specks too small to be stars (hot pixels / noise).

Usage:
    python star_enhance.py                  (opens a window to pick an image)
    python star_enhance.py my_image.png
    python star_enhance.py my_image.png --sigma 8 --star-size 21
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image


def choose_image():
    """Open a file picker window so the user can select any image."""
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()                    # hide the empty main window
    root.attributes("-topmost", True)  # make the picker appear in front
    path = filedialog.askopenfilename(
        title="Select an image to enhance",
        filetypes=[("Image files", "*.png *.jpg *.jpeg *.tif *.tiff *.bmp"),
                   ("All files", "*.*")],
    )
    root.destroy()
    return path


def load_image(path):
    """Load an image as a float array in the range 0..1 (RGB or grayscale)."""
    img = Image.open(path)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGB")
    elif img.mode not in ("RGB", "L", "I;16", "I"):
        img = img.convert("RGB")

    data = np.asarray(img).astype(np.float64)
    # 16-bit images go up to 65535, 8-bit up to 255
    max_val = 65535.0 if data.max() > 255 else 255.0
    return data / max_val


def to_grayscale(data):
    """Remove all color, keeping only brightness (luminance)."""
    if data.ndim == 2:
        return data
    r, g, b = data[..., 0], data[..., 1], data[..., 2]
    return 0.299 * r + 0.587 * g + 0.114 * b


def _window_filter(data, size, func):
    """
    Apply a square size x size window filter (np.minimum, np.maximum or
    np.add) using only numpy. Done one axis at a time to stay fast.
    """
    pad = size // 2
    for axis in (0, 1):
        padded = np.pad(data, [(pad, pad) if a == axis else (0, 0) for a in (0, 1)],
                        mode="edge")
        n = data.shape[axis]
        out = np.take(padded, range(0, n), axis=axis).copy()
        for offset in range(1, size):
            out = func(out, np.take(padded, range(offset, offset + n), axis=axis))
        data = out
    return data


def remove_background(gray, star_size=15):
    """
    White top-hat filter: subtract the local background so only features
    smaller than `star_size` pixels across remain. Large glowing regions
    (nebulae, light pollution, gradients) are removed; stars are kept.
    """
    background = _window_filter(_window_filter(gray, star_size, np.minimum),
                                star_size, np.maximum)
    return gray - background


def noise_threshold(data, sigma=5.0):
    """
    Keep pixels more than `sigma` times the noise level above the background.
    Noise is measured robustly (median absolute deviation) so the stars
    themselves don't inflate the estimate.
    """
    median = np.median(data)
    mad = np.median(np.abs(data - median))
    noise = 1.4826 * mad  # converts MAD to a standard-deviation estimate
    if noise == 0:
        noise = data.std() or 1e-6
    return data > median + sigma * noise


def remove_specks(mask, min_pixels=3):
    """
    Drop isolated specks (hot pixels, noise): a pixel is kept only if at
    least `min_pixels` pixels in its 3x3 neighbourhood also passed.
    """
    neighbours = _window_filter(mask.astype(np.float64), 3, np.add)
    return mask & (neighbours >= min_pixels)


def count_stars(values, mask):
    """Count stars as local brightness peaks inside the mask."""
    peaks = mask & (values == _window_filter(values, 5, np.maximum))
    return int(peaks.sum())


def isolate_stars(gray, star_size=15, sigma=5.0, min_pixels=3):
    """Run the full star isolation. Returns (star image 0..1, star count)."""
    tophat = remove_background(gray, star_size)
    mask = noise_threshold(tophat, sigma)
    mask = remove_specks(mask, min_pixels)
    count = count_stars(tophat, mask)

    # Show kept stars with their brightness, scaled so the brightest are white
    stars = np.where(mask, tophat, 0.0)
    if count:
        top = np.percentile(stars[mask], 99)
        stars = np.clip(stars / top, 0, 1)
    return stars, count


def show_done_popup(out, count, finished):
    """Pop up a message saying where and when the file was saved."""
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()                    # hide the empty main window
    root.attributes("-topmost", True)  # make the pop-up appear in front
    messagebox.showinfo(
        "Download complete",
        f"Processed image saved.\n\n"
        f"Stars found: {count}\n"
        f"File: {out.name}\n"
        f"Folder: {out.parent}\n"
        f"Completed: {finished:%B %d, %Y at %I:%M:%S %p}",
        parent=root,
    )
    root.destroy()


def save_image(stars, path):
    """Save the processed star image as a PNG next to the original."""
    out = path.with_name(path.stem + "_stars.png")
    Image.fromarray((stars * 255).round().astype(np.uint8)).save(out)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("image", nargs="?", help="Path to the image file")
    parser.add_argument("--sigma", type=float, default=5.0,
                        help="How far above the noise a pixel must be to count "
                             "as a star (default 5; higher = only brighter stars)")
    parser.add_argument("--star-size", type=int, default=15,
                        help="Largest star diameter in pixels; anything wider is "
                             "treated as background (default 15)")
    parser.add_argument("--min-pixels", type=int, default=3,
                        help="Smallest speck kept, in pixels (default 3)")
    args = parser.parse_args()

    path = args.image or choose_image()
    if not path:
        sys.exit("No image selected.")
    path = Path(path)
    if not path.exists():
        sys.exit(f"File not found: {path}")

    original = load_image(path)
    gray = to_grayscale(original)
    stars, count = isolate_stars(gray, args.star_size, args.sigma,
                                 args.min_pixels)
    print(f"Found {count} stars")

    out = save_image(stars, path)
    finished = datetime.now()
    print(f"Saved {out} at {finished:%Y-%m-%d %H:%M:%S}")
    show_done_popup(out, count, finished)


if __name__ == "__main__":
    main()
