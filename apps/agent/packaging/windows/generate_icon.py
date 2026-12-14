"""Generate a valid Windows multi-resolution BMP-based ICO file using Python stdlib only."""

from __future__ import annotations

import math
import struct
from pathlib import Path

OUT_PATH = Path(__file__).resolve().parent / "nexttrace-agent.ico"


def _render_icon_rgba(size: int) -> bytes:
    """Render an original geometric NextTrace shield-node emblem at size x size BGRA top-down."""
    # Colors in (B, G, R, A)
    slate_dark = (42, 23, 15, 255)      # #0F172A
    slate_mid = (64, 41, 30, 255)       # #1E293B
    accent_blue = (235, 99, 37, 255)    # #2563EB
    trace_light = (250, 248, 248, 255)  # #F8FAFA
    transparent = (0, 0, 0, 0)

    buf = bytearray(size * size * 4)
    center = (size - 1) / 2.0
    radius = size * 0.44
    inner_r = size * 0.34

    for y in range(size):
        for x in range(size):
            idx = (y * size + x) * 4
            dx = x - center
            dy = y - center
            # Rounded-square / shield badge silhouette
            corner = max(abs(dx), abs(dy))
            dist = math.hypot(dx, dy)
            px = transparent

            if corner <= radius and dist <= radius * 1.18:
                px = slate_dark
                if dist <= inner_r:
                    px = slate_mid
                # Crisp accent border ring
                if inner_r <= dist <= inner_r + max(1.0, size * 0.06):
                    px = accent_blue

                # Diagonal diagnostic trace pulse (3 crisp points)
                nx = dx / size
                ny = dy / size
                if (
                    abs(ny + 0.10 - (-0.45 * nx)) < 0.08
                    and -0.24 <= nx <= 0.24
                ):
                    px = trace_light
                if math.hypot(nx - 0.16, ny + 0.14) <= 0.11:
                    px = accent_blue
                if math.hypot(nx - 0.16, ny + 0.14) <= 0.055:
                    px = trace_light

            buf[idx : idx + 4] = bytes(px)
    return bytes(buf)


def _bmp_ico_entry(size: int) -> bytes:
    bgra = _render_icon_rgba(size)
    row_bytes = size * 4
    # ICO DIBs store pixel rows bottom-to-top and declare height = size * 2 (XOR + AND mask)
    xor_rows = b"".join(
        bgra[(size - 1 - y) * row_bytes : (size - y) * row_bytes] for y in range(size)
    )
    and_stride = ((size + 31) // 32) * 4
    and_mask = b"\x00" * (and_stride * size)
    header = struct.pack(
        "<IIIHHIIIIII",
        40,              # biSize
        size,            # biWidth
        size * 2,        # biHeight (includes AND mask)
        1,               # biPlanes
        32,              # biBitCount (BGRA)
        0,               # biCompression (BI_RGB)
        len(xor_rows) + len(and_mask),
        0,
        0,
        0,
        0,
    )
    return header + xor_rows + and_mask


def build_ico(output: Path = OUT_PATH) -> Path:
    sizes = (16, 32, 48, 64)
    images = [_bmp_ico_entry(s) for s in sizes]
    ico_header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    directory = bytearray()
    for s, data in zip(sizes, images, strict=True):
        directory.extend(
            struct.pack(
                "<BBBBHHII",
                s if s < 256 else 0,
                s if s < 256 else 0,
                0,
                0,
                1,
                32,
                len(data),
                offset,
            )
        )
        offset += len(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(ico_header + bytes(directory) + b"".join(images))
    return output


if __name__ == "__main__":
    written = build_ico()
    print(f"Generated {written} ({written.stat().st_size} bytes)")
