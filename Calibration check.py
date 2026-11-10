
import requests
import json

BASE_URL = "https://nova.astrometry.net/api"


def check_calibration(job_id):
    """Check the status and calibration of an Astrometry.net job."""

    try:
        # 1. Get job status
        status_url = f"{BASE_URL}/jobs/{job_id}"
        response = requests.get(status_url, timeout=20)
        response.raise_for_status()

        status_data = response.json()
        status = status_data.get("status", "unknown")

        print(f"\nJob ID: {job_id}")
        print(f"Status: {status}")

        # 2. Check whether solving succeeded
        if status != "success":
            print("Calibration is not available yet.")
            return

        # 3. Retrieve calibration
        calibration_url = (
            f"{BASE_URL}/jobs/{job_id}/calibration/"
        )

        response = requests.get(calibration_url, timeout=20)
        response.raise_for_status()

        calibration = response.json()

        if not calibration:
            print("No calibration data returned.")
            return

        # 4. Display calibration
        print("\n--- CALIBRATION RESULTS ---")

        fields = {
            "ra": "Right Ascension (degrees)",
            "dec": "Declination (degrees)",
            "pixscale": "Pixel Scale (arcsec/pixel)",
            "orientation": "Orientation (degrees)",
            "parity": "Parity",
            "radius": "Field Radius (degrees)"
        }

        for key, label in fields.items():
            value = calibration.get(key, "N/A")
            print(f"{label}: {value}")

        print("\nFull calibration JSON:")
        print(json.dumps(calibration, indent=4))

    except requests.exceptions.RequestException as e:
        print(f"API connection error: {e}")

    except ValueError:
        print("Could not decode API response as JSON.")


if __name__ == "__main__":
    job_id = input("Enter Astrometry.net Job ID: ").strip()

    check_calibration(job_id)
