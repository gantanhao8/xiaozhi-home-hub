#!/usr/bin/env python3
"""Archive the firmware currently in xiaozhi-esp32/build together with its provenance.

The build directory is overwritten by every build, so a known-good firmware only
stays recoverable if it is copied out before the next one starts.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT / "xiaozhi-esp32"
BOARD_DIR = Path("main/boards/espressif/esp-sparkbot")
# Untracked board files an archive needs to be rebuildable: layout files and
# the board's own animations.
BOARD_FILES = ("assets", "emoji")


def git(*args):
    result = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True)
    return result.stdout.decode("utf-8", "replace").strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="archive name, e.g. esp-sparkbot_zh-CN_emote_v1")
    parser.add_argument("--note", default="", help="what this build changes")
    parser.add_argument(
        "--no-patch",
        action="store_true",
        help="record the build as unmodified upstream (no source diff)",
    )
    args = parser.parse_args()

    build = REPO / "build"
    source = build / "merged-binary.bin"
    if not source.is_file():
        sys.exit(f"missing {source}")

    destination = ROOT / "firmware" / args.name
    if destination.exists():
        sys.exit(f"archive already exists, refusing to overwrite: {destination}")
    destination.mkdir(parents=True)

    data = source.read_bytes()
    (destination / "merged-binary.bin").write_bytes(data)
    shutil.copyfile(build / "flash_args", destination / "flash_args.txt")

    if not args.no_patch:
        diff = subprocess.run(["git", "-C", str(REPO), "diff"], capture_output=True)
        (destination / "changes.patch").write_bytes(diff.stdout)
        for name in BOARD_FILES:
            source = REPO / BOARD_DIR / name
            if source.is_dir():
                shutil.copytree(source, destination / f"board-{name}")

    manifest = {
        "name": args.name,
        "archived_at": datetime.now().isoformat(timespec="seconds"),
        "note": args.note,
        "board": "espressif/esp-sparkbot",
        "upstream_commit": git("rev-parse", "HEAD"),
        "source": "unmodified upstream" if args.no_patch
                  else "upstream + changes.patch + board-assets/ + board-emoji/",
        "merged_binary_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "restore": f"python flash_firmware.py {args.name} --port COM4",
        "restore_note": (
            "Never write merged-binary.bin as one block at 0x0: its 0xFF filled gaps "
            "would erase NVS (Wi-Fi credentials, account binding). flash_firmware.py "
            "writes around NVS."
        ),
    }
    (destination / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"archived {len(data)} bytes -> {destination}")
    print("sha256", manifest["sha256"])


if __name__ == "__main__":
    main()
