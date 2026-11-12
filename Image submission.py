
import requests
import json
import os
import time


BASE_URL = "https://nova.astrometry.net/api"


def upload_to_astrometry(image_path, api_key, timeout=300):
    """
    Upload an image and wait for Astrometry.net to assign a job ID.

    Returns:
        jobid, subid
    """

    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")

    # STEP 1: Login
    print("Logging into Astrometry.net...")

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

    # STEP 2: Upload image
    print("Uploading image...")

    upload_data = {
        "session": session,
        "publicly_visible": "y",
        "allow_commercial_use": "n",
        "allow_modifications": "n"
    }

    with open(image_path, "rb") as image_file:

        upload_response = requests.post(
            f"{BASE_URL}/upload",
            data={
                "request-json": json.dumps(upload_data)
            },
            files={
                "file": (
                    os.path.basename(image_path),
                    image_file
                )
            },
            timeout=120
        )

    upload_response.raise_for_status()
    upload_result = upload_response.json()

    if upload_result.get("status") != "success":
        raise RuntimeError(f"Upload failed: {upload_result}")

    subid = upload_result["subid"]

    print(f"Upload successful! Submission ID: {subid}")

    # STEP 3: Wait for job ID
    print("Waiting for Astrometry.net to assign a job ID...")

    start_time = time.time()

    while time.time() - start_time < timeout:

        status_response = requests.get(
            f"{BASE_URL}/submissions/{subid}",
            timeout=30
        )

        status_response.raise_for_status()
        status_data = status_response.json()

        jobs = status_data.get("jobs") or []

        if jobs:
            jobid = jobs[0]

            print(f"Job ID assigned: {jobid}")

            return jobid, subid

        print("Still processing submission...")
        time.sleep(5)

    raise TimeoutError(
        f"No job ID assigned within {timeout} seconds. "
        f"Submission ID: {subid}"
    )


def check_submission(subid):
    """
    Check a previously uploaded image using its submission ID.
    """

    response = requests.get(
        f"{BASE_URL}/submissions/{subid}",
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    return {
        "subid": subid,
        "jobs": data.get("jobs") or [],
        "processing": not bool(data.get("jobs"))
    }


# =====================================
# MAIN PROGRAM
# =====================================

if __name__ == "__main__":

    API_KEY = "vxoktrjhlmxvuwlk"

    IMAGE_PATH = r"C:\Users\kocol\OneDrive\Desktop\20261106_044233449_iOS.jpg"

    jobid, subid = upload_to_astrometry(
        IMAGE_PATH,
        API_KEY
    )

    print("\n========== RESULTS ==========")
    print("Job ID:", jobid)
    print("Submission ID:", subid)

    # Check submission again later
    status = check_submission(subid)

    print("\n========== STATUS ==========")
    print(status)
