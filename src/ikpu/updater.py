import os
import shutil
import zipfile
from datetime import datetime
from glob import glob

import requests

from ikpu.config import LANGUAGES, DATA_DIR, ARCHIVE_DIR, DASHBOARD_URL, EXCEL_URL

MAX_ARCHIVE = 4


def ikpu_file_path(lang):
    return os.path.join(DATA_DIR, f"ikpu_codes_{lang}.xlsx")


def get_remote_count():
    resp = requests.get(DASHBOARD_URL, params={"lang": "ru"}, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    return data.get("mxikCount", 0)


def get_local_count(lang):
    path = ikpu_file_path(lang)
    if not os.path.exists(path):
        return 0
    try:
        import pandas as pd

        df = pd.read_excel(path)
        return len(df)
    except Exception:
        return 0


def archive_file(lang):
    path = ikpu_file_path(lang)
    if not os.path.exists(path):
        return

    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_path = os.path.join(ARCHIVE_DIR, f"ikpu_codes_{lang}_{ts}.xlsx")
    shutil.copy2(path, archive_path)
    print(f"Archived: {archive_path}")

    pattern = os.path.join(ARCHIVE_DIR, f"ikpu_codes_{lang}_*.xlsx")
    archives = sorted(glob(pattern))
    while len(archives) > MAX_ARCHIVE:
        old = archives.pop(0)
        os.remove(old)
        print(f"Removed old archive: {old}")


def download_file(lang):
    print(f"Downloading IKPU [{lang}]...")
    resp = requests.get(EXCEL_URL, params={"lang": lang}, timeout=120, stream=True)
    resp.raise_for_status()

    os.makedirs(DATA_DIR, exist_ok=True)
    path = ikpu_file_path(lang)
    tmp_path = path + ".tmp"
    with open(tmp_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)

    try:
        with zipfile.ZipFile(tmp_path) as zf:
            zf.testzip()
    except (zipfile.BadZipFile, Exception) as e:
        os.remove(tmp_path)
        raise RuntimeError(f"Downloaded file [{lang}] is corrupted: {e}")

    os.replace(tmp_path, path)
    size_mb = os.path.getsize(path) / 1024 / 1024
    print(f"Saved: {path} ({size_mb:.1f} MB)")


def check_and_update():
    """Check for catalog updates and download new files if available. Returns True if updated."""
    print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Checking for IKPU updates...")

    try:
        remote_count = get_remote_count()
        print(f"Remote catalog: {remote_count} entries")
    except Exception as e:
        print(f"API request error: {e}")
        return False

    updated = False
    for lang in LANGUAGES:
        local_count = get_local_count(lang)
        print(f"  [{lang}] local: {local_count}, remote: {remote_count}")

        if remote_count > local_count:
            try:
                archive_file(lang)
                download_file(lang)
                updated = True
            except Exception as e:
                print(f"  [{lang}] Download error: {e}")
        else:
            print(f"  [{lang}] Up to date")

    return updated


def main():
    check_and_update()


if __name__ == "__main__":
    main()
