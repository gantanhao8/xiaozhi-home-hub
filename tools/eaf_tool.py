#!/usr/bin/env python3
"""Convert between PNG frame sequences and EAF animations.

EAF is the animation container that esp_emote_gfx decodes for the xiaozhi
emote display (see gfx_eaf_dec.c). A file is a frame table followed by image
frames, each carrying a 256-colour palette and run-length coded blocks of
pixel rows, and it ends with a flag frame that the player skips.

    eaf_tool.py decode INPUT.eaf --out DIR [--sheet PNG]
    eaf_tool.py encode OUTPUT.eaf --frames DIR [--scale 0.6]
"""
import argparse
import struct
from pathlib import Path

from PIL import Image

FILE_MAGIC = b"\x89EAF"
FRAME_MAGIC = b"\x5a\x5a"
IMAGE_FRAME_HEAD = b"_S\x00" + b"\x00" * 5 + b"\x01"  # "_S", pad byte, version 1
FLAG_FRAME = b"\x5a\x5a_C"
BIT_DEPTH_8 = 8
PALETTE_ENTRIES = 1 << BIT_DEPTH_8
RLE = 0
RAW = 5


def to_rgb565(red, green, blue):
    """Colour as the device builds it from a palette entry."""
    return ((red & 0xF8) << 8) | ((green & 0xFC) << 3) | ((blue & 0xF8) >> 3)


def decode_bytes(data):
    """Return (width, height, frames) as the device sees them.

    Each frame is (RGB565 palette, index bytes). Frames of one file may carry
    different palettes: the decoder reads the palette of every frame.
    """
    if data[:4] != FILE_MAGIC:
        raise ValueError("not an EAF file: bad magic")
    total = struct.unpack_from("<I", data, 4)[0]
    checksum, stored_len = struct.unpack_from("<II", data, 8)
    if sum(data[16:16 + stored_len]) & 0xFFFFFFFF != checksum:
        raise ValueError("EAF checksum mismatch")
    base = 16 + total * 8
    size = None
    frames = []
    for index in range(total):
        length, offset = struct.unpack_from("<II", data, 16 + index * 8)
        frame = data[base + offset: base + offset + length + len(FRAME_MAGIC)]
        if frame[:2] != FRAME_MAGIC:
            raise ValueError(f"frame {index}: bad frame magic")
        if frame[2:4] != b"_S":
            continue  # flag frame, not played
        if frame[11] != BIT_DEPTH_8:
            raise ValueError(f"frame {index}: unsupported bit depth {frame[11]}")
        width, height, blocks, block_height = struct.unpack_from("<HHHH", frame, 12)
        lengths = struct.unpack_from("<%dI" % blocks, frame, 20)
        palette_at = 20 + blocks * 4
        raw_palette = frame[palette_at: palette_at + PALETTE_ENTRIES * 4]
        if len(raw_palette) != PALETTE_ENTRIES * 4:
            raise ValueError(f"frame {index}: truncated palette")
        # Entries are (blue, green, red, alpha); all zero means transparent.
        current = [0 if not any(entry) else to_rgb565(entry[2], entry[1], entry[0])
                   for entry in struct.iter_unpack("<BBBB", raw_palette)]
        if size is None:
            size = (width, height)
        elif size != (width, height):
            raise ValueError(f"frame {index}: size differs from frame 0")
        pos = palette_at + PALETTE_ENTRIES * 4
        pixels = bytearray(width * height)
        for block, block_len in enumerate(lengths):
            rows = min(block_height, height - block * block_height)
            count = width * rows
            start = block * block_height * width
            encoding, payload = frame[pos], frame[pos + 1: pos + block_len]
            pos += block_len
            if encoding == RLE:
                out = bytearray()
                cursor = 0
                while cursor + 1 < len(payload):
                    out += bytes((payload[cursor + 1],)) * payload[cursor]
                    cursor += 2
            elif encoding == RAW:
                out = bytearray(payload)
            else:
                raise ValueError(f"frame {index} block {block}: encoding {encoding} not handled")
            if len(out) != count:
                raise ValueError(f"frame {index} block {block}: {len(out)} pixels, expected {count}")
            pixels[start: start + count] = out
        frames.append((current, bytes(pixels)))
    return size[0], size[1], frames


def decode(path):
    return decode_bytes(Path(path).read_bytes())


def to_images(width, height, frames):
    images = []
    for palette, pixels in frames:
        colors = [channel for color in palette
                  for channel in (((color >> 11) & 0x1F) << 3, ((color >> 5) & 0x3F) << 2,
                                  (color & 0x1F) << 3)]
        image = Image.frombytes("P", (width, height), pixels)
        image.putpalette(colors + [0] * (768 - len(colors)))
        images.append(image.convert("RGB"))
    return images


def rle(indices):
    out = bytearray()
    pos = 0
    while pos < len(indices):
        run = 1
        while run < 255 and pos + run < len(indices) and indices[pos + run] == indices[pos]:
            run += 1
        out += bytes((run, indices[pos]))
        pos += run
    return bytes(out)


def flatten(images):
    """Composite same-sized images on black and quantize them to one shared palette."""
    width, height = images[0].size
    sheet = Image.new("RGB", (width, height * len(images)))
    for number, image in enumerate(images):
        if image.size != (width, height):
            raise ValueError(f"frame {number} is {image.size}, expected {(width, height)}")
        background = Image.new("RGB", image.size, (0, 0, 0))
        if image.mode in ("RGBA", "LA", "P"):
            image = image.convert("RGBA")
            background.paste(image, mask=image.getchannel("A"))
        else:
            background.paste(image.convert("RGB"))
        sheet.paste(background, (0, number * height))
    master = sheet.quantize(colors=PALETTE_ENTRIES, method=Image.Quantize.MEDIANCUT,
                            dither=Image.Dither.NONE)
    palette = (master.getpalette() or [])[:PALETTE_ENTRIES * 3]
    palette += [0] * (PALETTE_ENTRIES * 3 - len(palette))
    frames = [sheet.crop((0, top, width, top + height)).quantize(
        palette=master, dither=Image.Dither.NONE).tobytes()
        for top in range(0, sheet.height, height)]
    return width, height, palette, frames


def encode_bytes(images, block_height):
    width, height, palette, frames = flatten(images)
    # An all-zero entry means transparent to the decoder, so black is stored opaque.
    palette_bytes = b"".join(bytes((palette[i + 2], palette[i + 1], palette[i], 255))
                             for i in range(0, PALETTE_ENTRIES * 3, 3))

    bodies = []
    for pixels in frames:
        blocks = []
        for top in range(0, height, block_height):
            rows = min(block_height, height - top)
            blocks.append(bytes((RLE,)) + rle(pixels[top * width: (top + rows) * width]))
        head = IMAGE_FRAME_HEAD + bytes((BIT_DEPTH_8,))
        head += struct.pack("<HHHH", width, height, len(blocks), block_height)
        head += struct.pack("<%dI" % len(blocks), *(len(block) for block in blocks))
        bodies.append(FRAME_MAGIC + head + palette_bytes + b"".join(blocks))
    bodies.append(FLAG_FRAME)

    table, offset = bytearray(), 0
    for body in bodies:
        table += struct.pack("<II", len(body) - len(FRAME_MAGIC), offset)
        offset += len(body)
    payload = bytes(table) + b"".join(bodies)
    data = FILE_MAGIC + struct.pack("<III", len(bodies), sum(payload) & 0xFFFFFFFF, len(payload)) + payload

    # Read the result back the way the device does before handing it out.
    decoded = decode_bytes(data)
    expected_palette = [to_rgb565(*palette[i:i + 3]) for i in range(0, PALETTE_ENTRIES * 3, 3)]
    if ((decoded[0], decoded[1]) != (width, height) or len(decoded[2]) != len(frames)
            or any(palette != expected_palette or pixels != source
                   for (palette, pixels), source in zip(decoded[2], frames))):
        raise ValueError("round trip failed: size, palette or pixels differ")
    return data, len(frames)


def contact_sheet(images, path):
    width, height = images[0].size
    columns = min(len(images), 8)
    rows = (len(images) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * (width + 4) + 4, rows * (height + 4) + 4), (40, 40, 60))
    for number, image in enumerate(images):
        sheet.paste(image, (4 + number % columns * (width + 4), 4 + number // columns * (height + 4)))
    sheet.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    decode_parser = commands.add_parser("decode", help="write the playable frames of an EAF as PNG files")
    decode_parser.add_argument("eaf", type=Path)
    decode_parser.add_argument("--out", type=Path, required=True)
    decode_parser.add_argument("--sheet", type=Path, help="also write a contact sheet PNG")

    encode_parser = commands.add_parser("encode", help="build an EAF file from PNG frames")
    encode_parser.add_argument("eaf", type=Path)
    encode_parser.add_argument("--frames", type=Path, required=True, help="directory of PNG frames, sorted by name")
    encode_parser.add_argument("--scale", type=float, default=1.0)
    encode_parser.add_argument("--block-height", type=int, default=4)
    args = parser.parse_args()

    if args.command == "decode":
        images = to_images(*decode(args.eaf))
        args.out.mkdir(parents=True, exist_ok=True)
        for number, image in enumerate(images):
            image.save(args.out / f"frame_{number:04d}.png")
        print(f"{args.eaf.name}: {len(images)} playable frames, {images[0].size[0]}x{images[0].size[1]}")
        if args.sheet:
            contact_sheet(images, args.sheet)
            print(f"contact sheet: {args.sheet}")
        return

    paths = sorted(path for path in args.frames.iterdir() if path.suffix.lower() == ".png")
    if not paths:
        raise SystemExit(f"no PNG frames in {args.frames}")
    images = [Image.open(path) for path in paths]
    if args.scale != 1.0:
        width, height = images[0].size
        images = [image.resize((round(width * args.scale), round(height * args.scale)), Image.LANCZOS)
                  for image in images]
    data, frame_count = encode_bytes(images, args.block_height)
    args.eaf.parent.mkdir(parents=True, exist_ok=True)
    args.eaf.write_bytes(data)
    print(f"{args.eaf}: {frame_count} frames, {images[0].size[0]}x{images[0].size[1]}, {len(data)} bytes")


if __name__ == "__main__":
    main()
