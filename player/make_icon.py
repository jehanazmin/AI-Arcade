"""Draws the AI Arcade icon (original art): a joystick on a purple tile with three game buttons.

    python player/make_icon.py      -> player/assets/ai-arcade.png and ai-arcade.ico
Standard library only.
"""
import math
import struct
import zlib
from pathlib import Path

SIZE = 256
OUT = Path(__file__).parent / "assets"


def clamp(value):
    return max(0.0, min(1.0, value))


def rounded_box(x, y, cx, cy, half_w, half_h, radius):
    qx, qy = abs(x - cx) - half_w + radius, abs(y - cy) - half_h + radius
    outside = math.hypot(max(qx, 0), max(qy, 0))
    return outside + min(max(qx, qy), 0) - radius


def circle(x, y, cx, cy, r):
    return math.hypot(x - cx, y - cy) - r


def segment(x, y, ax, ay, bx, by, r):
    px, py, dx, dy = x - ax, y - ay, bx - ax, by - ay
    t = clamp((px * dx + py * dy) / (dx * dx + dy * dy))
    return math.hypot(px - dx * t, py - dy * t) - r


def blend(base, color, coverage):
    return tuple(b + (c - b) * coverage for b, c in zip(base, color))


def pixel(x, y):
    tile = rounded_box(x, y, 128, 128, 120, 120, 48)
    if tile > 1:
        return (0, 0, 0, 0)
    t = y / SIZE
    color = (0.36 - 0.12 * t, 0.16 - 0.06 * t, 0.62 - 0.18 * t)            # purple, darker at the bottom
    glow = clamp(1 - circle(x, y, 128, 70, 0) / 150)
    color = blend(color, (0.55, 0.35, 0.85), glow * 0.35)
    shapes = [
        (rounded_box(x, y, 128, 196, 78, 22, 20), (0.10, 0.06, 0.20)),          # base
        (rounded_box(x, y, 128, 190, 74, 16, 16), (0.20, 0.13, 0.35)),          # base top
        (segment(x, y, 128, 184, 128, 96, 9), (0.85, 0.85, 0.92)),              # stick
        (circle(x, y, 128, 82, 30), (0.95, 0.27, 0.35)),                        # ball
        (circle(x, y, 118, 72, 9), (1.0, 0.62, 0.66)),                          # shine
        (circle(x, y, 74, 190, 8), (1.0, 0.80, 0.20)),                          # three game buttons
        (circle(x, y, 168, 190, 8), (0.20, 0.85, 0.75)),
        (circle(x, y, 190, 190, 8), (0.98, 0.45, 0.75)),
    ]
    for distance, shade in shapes:
        color = blend(color, shade, clamp(0.5 - distance))
    alpha = clamp(0.5 - tile)
    return tuple(int(round(channel * 255)) for channel in color) + (int(round(alpha * 255)),)


def png(width, height, pixels):
    raw = b"".join(b"\x00" + bytes(v for p in pixels[row * width:(row + 1) * width] for v in p) for row in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    OUT.mkdir(exist_ok=True)
    big = [pixel(x + 0.5, y + 0.5) for y in range(SIZE) for x in range(SIZE)]
    data = png(SIZE, SIZE, big)
    (OUT / "ai-arcade.png").write_bytes(data)
    # A Windows .ico may hold a PNG image directly (Windows Vista and later).
    header = struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(data), 22)
    (OUT / "ai-arcade.ico").write_bytes(header + data)
    print("wrote", OUT / "ai-arcade.png", "and ai-arcade.ico")


if __name__ == "__main__":
    main()
