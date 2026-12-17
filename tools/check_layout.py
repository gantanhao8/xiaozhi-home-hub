#!/usr/bin/env python3
"""Check that every element of an emote layout.json lands inside the panel.

Offsets follow gfx_obj_cal_aligned_pos() in esp_emote_gfx: for centred
alignments the offset is added to the centred position of the object.
"""
import argparse
import json
import sys
from pathlib import Path

# Sizes that are only known once the asset pack is mounted on the device.
# Keep them in sync with the collections named in pack_config.json and with
# main/boards/espressif/esp-sparkbot/emoji/.
SIZES = {
    "eye_anim": (62, 80),
    "emerg_dlg": (62, 80),
    "listen_anim": (60, 28),
    "status_icon": (30, 30),
    "charge_icon": (16, 16),
    "qrcode": (140, 140),
}


def bounds(item, width, height):
    w, h = SIZES.get(item["name"], (item.get("width", 0), item.get("height", 0)))
    align, x, y = item["align"], item["x"], item["y"]
    if align == "GFX_ALIGN_TOP_MID":
        left, top = (width - w) // 2 + x, y
    elif align == "GFX_ALIGN_LEFT_MID":
        left, top = x, (height - h) // 2 + y
    elif align == "GFX_ALIGN_CENTER":
        left, top = (width - w) // 2 + x, (height - h) // 2 + y
    else:
        sys.exit(f"unsupported alignment {align} for {item['name']}")
    return left, top, left + w, top + h


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layout", type=Path)
    parser.add_argument("--width", type=int, default=240)
    parser.add_argument("--height", type=int, default=240)
    args = parser.parse_args()

    failed = False
    for item in json.loads(args.layout.read_text(encoding="utf-8")):
        if item["name"] not in SIZES and not (item.get("width") and item.get("height")):
            continue
        left, top, right, bottom = bounds(item, args.width, args.height)
        inside = left >= 0 and top >= 0 and right <= args.width and bottom <= args.height
        failed |= not inside
        print(f"{item['name']:14s} x={left:4d}..{right:<4d} y={top:4d}..{bottom:<4d} {'ok' if inside else 'OUT OF PANEL'}")
        if item["name"] == "eye_anim":
            mirrored = (args.width - right, args.width - left)
            overlap = mirrored[0] < right
            failed |= overlap
            print(f"{'':14s} mirrored copy x={mirrored[0]}..{mirrored[1]}, gap={mirrored[0] - right} "
                  f"{'EYES OVERLAP' if overlap else 'ok'}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
