"""Pick a HEIC/HEIF image and save it as a PNG.

Setup (once, in the VS Code terminal):
    pip install pillow pillow-heif
Run:
    Press the Run button (top right) in VS Code, or: python app.py
"""
from pathlib import Path
from tkinter import Tk, filedialog, messagebox

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()  # lets Pillow open .heic/.heif files


def heic_to_png(heic_path: Path) -> Path:
    """Convert one HEIC file to PNG and return the new file's path."""
    png_path = heic_path.with_suffix(".png")
    with Image.open(heic_path) as img:
        img = ImageOps.exif_transpose(img)  # respect phone rotation
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
        img.save(png_path, format="PNG")
    return png_path


def main():
    root = Tk()
    root.withdraw()  # hide the empty main window
    root.attributes("-topmost", True)  # keep the picker in front of VS Code

    files = filedialog.askopenfilenames(
        title="Choose HEIC files to convert",
        filetypes=[("HEIC images", "*.heic *.heif"), ("All files", "*.*")],
    )
    if not files:
        print("No files selected.")
        return

    converted, failed = [], []
    for f in files:
        try:
            png = heic_to_png(Path(f))
            converted.append(png)
            print(f"Saved: {png}")
        except Exception as e:
            failed.append(f)
            print(f"Failed: {f} ({e})")

    summary = f"Converted {len(converted)} file(s)."
    if failed:
        summary += f"\nCould not convert {len(failed)} file(s)."
    messagebox.showinfo("HEIC to PNG", summary)


if __name__ == "__main__":
    main()
