#!/usr/bin/env python3
"""Flash an archived firmware to the robot head without touching the NVS partition.

merged-binary.bin is one contiguous image starting at 0x0 whose gaps are 0xFF
filled, and esptool writes those gaps too. Writing it as a single block would
erase NVS (0x9000..0xD000), which holds the Wi-Fi credentials and the account
binding, so the image is written as two parts that leave that region alone.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NVS_START = 0x9000
NVS_END = 0xD000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="archive name under firmware/")
    parser.add_argument("--port", default="COM4")
    parser.add_argument("--baud", type=int, default=921600)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="verify the archive and print the esptool command without flashing",
    )
    args = parser.parse_args()

    archive = ROOT / "firmware" / args.name
    data = (archive / "merged-binary.bin").read_bytes()
    manifest = json.loads((archive / "manifest.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256(data).hexdigest()
    if digest != manifest["sha256"]:
        sys.exit(f"checksum mismatch: manifest says {manifest['sha256']}, file is {digest}")
    print(f"verified {args.name}: {len(data)} bytes, sha256 {digest[:16]}...")
    print(f"note: {manifest.get('note', '')[:120]}")

    # Flash options belong to the write-flash subcommand in esptool 5.x.
    esptool = [
        sys.executable, "-m", "esptool",
        "--chip", "esp32s3", "--port", args.port, "--baud", str(args.baud),
        "write-flash", "--flash-mode", "dio", "--flash-freq", "80m", "--flash-size", "16MB",
    ]
    with tempfile.TemporaryDirectory(dir=ROOT) as workdir:
        head = Path(workdir) / "head.bin"
        tail = Path(workdir) / "tail.bin"
        head.write_bytes(data[:NVS_START])
        tail.write_bytes(data[NVS_END:])
        command = esptool + ["0x0", str(head), hex(NVS_END), str(tail)]
        print(f"writing 0x0..{hex(NVS_START)} ({NVS_START} bytes) and "
              f"{hex(NVS_END)}..{hex(len(data))} ({len(data) - NVS_END} bytes), "
              f"leaving NVS {hex(NVS_START)}..{hex(NVS_END)} untouched")
        if args.dry_run:
            return
        sys.exit(subprocess.run(command).returncode)


if __name__ == "__main__":
    main()
