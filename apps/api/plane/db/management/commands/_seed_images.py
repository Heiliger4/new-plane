"""
Dependency-free PNG generation for seed profile pictures and cover images.

Avatars are an initials badge on a colour picked deterministically from the
user's email, so every rerun produces the same picture for the same person.
"""

import hashlib
import math
import struct
import zlib

# 5x7 bitmap glyphs for A-Z; each row is 5 bits, most significant bit on the left.
_FONT = {
    "A": (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "B": (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E),
    "D": (0x1E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1E),
    "E": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F),
    "F": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    "G": (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F),
    "H": (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "I": (0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "J": (0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11),
    "L": (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    "M": (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11),
    "N": (0x11, 0x11, 0x19, 0x15, 0x13, 0x11, 0x11),
    "O": (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "Q": (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D),
    "R": (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    "S": (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E),
    "T": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "V": (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "W": (0x11, 0x11, 0x11, 0x15, 0x15, 0x15, 0x0A),
    "X": (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    "Y": (0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04),
    "Z": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
}

# Saturated but readable backgrounds for white initials.
_PALETTE = [
    (37, 99, 235),
    (124, 58, 237),
    (219, 39, 119),
    (220, 38, 38),
    (234, 88, 12),
    (202, 138, 4),
    (22, 163, 74),
    (13, 148, 136),
    (8, 145, 178),
    (79, 70, 229),
    (190, 24, 93),
    (71, 85, 105),
]


def _png(width, height, rows, alpha=False):
    """Encode an RGB (or RGBA) image; `rows` yields `width * 3` (or `* 4`) bytes per row."""

    def chunk(tag, payload):
        body = tag + payload
        return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + bytes(row) for row in rows)
    header = struct.pack(">IIBBBBB", width, height, 8, 6 if alpha else 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def pick_colour(seed, offset=0):
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return _PALETTE[(digest[0] + offset) % len(_PALETTE)]


def initials_avatar_png(first_name, last_name, seed, size=256):
    """Square PNG with the person's initials in white on a colour derived from `seed`."""
    letters = [c for c in ((first_name or "")[:1] + (last_name or "")[:1]).upper() if c in _FONT] or ["?"]
    background = pick_colour(seed)
    # two 5px glyphs plus a 1px gap = 11 columns, scaled to about half the image width
    scale = max(1, size // 24)
    text_width = (len(letters) * 6 - 1) * scale
    text_height = 7 * scale
    left = (size - text_width) // 2
    top = (size - text_height) // 2

    rows = []
    for y in range(size):
        row = bytearray(background * size)
        glyph_row = (y - top) // scale
        if 0 <= y - top < text_height:
            for index, letter in enumerate(letters):
                bits = _FONT.get(letter)
                if bits is None:
                    continue
                for column in range(5):
                    if bits[glyph_row] & (1 << (4 - column)):
                        start = left + (index * 6 + column) * scale
                        for x in range(start, start + scale):
                            row[x * 3 : x * 3 + 3] = b"\xff\xff\xff"
        rows.append(row)
    return _png(size, size, rows)


def gradient_cover_png(seed, width=1200, height=300):
    """Wide diagonal gradient between two palette colours derived from `seed`."""
    start = pick_colour(seed)
    end = pick_colour(seed, offset=4)
    span = width + height - 2 or 1
    # the colour only depends on x + y, so each row is a window into one precomputed strip
    strip = b"".join(bytes(int(a + (b - a) * d / span) for a, b in zip(start, end)) for d in range(span + 1))
    rows = [strip[y * 3 : (y + width) * 3] for y in range(height)]
    return _png(width, height, rows)


def _star_contains(x, y, cx, cy, outer, inner, points=5):
    """Point-in-polygon test for a star centred on (cx, cy) pointing up."""
    vertices = []
    for index in range(points * 2):
        radius = outer if index % 2 == 0 else inner
        angle = math.pi * index / points - math.pi / 2
        vertices.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    inside = False
    j = len(vertices) - 1
    for i, (xi, yi) in enumerate(vertices):
        xj, yj = vertices[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def medal_png(colour, size=256):
    """Transparent PNG of a medal on a ribbon with a star, in the given RGB colour."""
    shade = tuple(int(c * 0.7) for c in colour)
    light = tuple(min(255, int(c + (255 - c) * 0.45)) for c in colour)
    ribbon_left, ribbon_right = (220, 38, 38), (37, 99, 235)
    cx, cy = size / 2, size * 0.62
    outer, ring = size * 0.34, size * 0.28
    rows = []
    for y in range(size):
        row = bytearray(size * 4)
        for x in range(size):
            pixel = None
            distance = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
            if distance <= outer:
                if _star_contains(x + 0.5, y + 0.5, cx, cy, ring * 0.75, ring * 0.32):
                    pixel = light
                elif distance <= ring:
                    pixel = colour
                else:
                    pixel = shade
            elif y < cy - outer * 0.6:
                # two ribbon tails meeting behind the medal
                band = size * 0.14
                left_edge = size * 0.22 + (y / size) * size * 0.22
                right_edge = size * 0.78 - (y / size) * size * 0.22
                if left_edge <= x <= left_edge + band:
                    pixel = ribbon_left
                elif right_edge - band <= x <= right_edge:
                    pixel = ribbon_right
            if pixel is not None:
                row[x * 4 : x * 4 + 4] = bytes(pixel) + b"\xff"
        rows.append(row)
    return _png(size, size, rows, alpha=True)


# ---------------------------------------------------------------- illustrated faces

_SKIN = [(141, 85, 36), (160, 102, 58), (198, 134, 66), (224, 172, 105), (107, 68, 35), (241, 194, 125)]
_HAIR = [
    (20, 20, 24),
    (45, 30, 22),
    (88, 58, 38),
    (140, 82, 45),
    (28, 22, 18),
    (34, 34, 60),
    (60, 40, 30),
    (150, 150, 158),
]
_SHIRTS = [(37, 99, 235), (13, 148, 136), (124, 58, 237), (234, 88, 12), (22, 163, 74), (71, 85, 105), (190, 24, 93)]
_BACKDROPS = [
    (100, 116, 139),
    (94, 106, 210),
    (45, 156, 140),
    (160, 110, 190),
    (214, 160, 90),
    (96, 165, 250),
    (120, 170, 120),
    (226, 132, 120),
]


def _darker(colour, factor=0.82):
    return tuple(int(c * factor) for c in colour)


def face_avatar_png(seed, size=256, supersample=2):
    """
    An illustrated head-and-shoulders portrait, drawn without any image library: skin tone, hair style and
    colour, glasses, shirt and backdrop all come from `seed`, so a person keeps the same face on every run.
    """
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    skin = _SKIN[digest[0] % len(_SKIN)]
    hair = _HAIR[digest[1] % len(_HAIR)]
    shirt = _SHIRTS[digest[2] % len(_SHIRTS)]
    backdrop = _BACKDROPS[digest[3] % len(_BACKDROPS)]
    style = digest[4] % 5  # 0 short, 1 long, 2 bun, 3 curly, 4 buzz
    glasses = digest[5] % 3 == 0
    beard = style in (0, 4) and digest[6] % 3 == 0
    skin_shade = _darker(skin)
    eye = (25, 25, 30)
    white = (245, 245, 245)

    def inside_ellipse(x, y, cx, cy, rx, ry):
        return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1

    def colour_at(x, y):
        # front to back: the first layer that covers the point wins
        for ex in (0.415, 0.585):
            d = math.hypot(x - ex, y - 0.47)
            if glasses and 0.045 <= d <= 0.056:
                return (30, 30, 35)
            if d <= 0.019:
                return eye
            if d <= 0.03 and y < 0.47:
                return white if not glasses else white
        if glasses and 0.455 <= x <= 0.545 and abs(y - 0.465) <= 0.005:
            return (30, 30, 35)
        for ex in (0.415, 0.585):
            if abs(x - ex) <= 0.035 and 0.405 <= y <= 0.418:
                return _darker(hair, 0.9)
        d = math.hypot(x - 0.5, y - 0.515)
        if 0.075 <= d <= 0.09 and y > 0.555 and abs(x - 0.5) < 0.06:
            return (120, 40, 40)
        if beard and inside_ellipse(x, y, 0.5, 0.56, 0.17, 0.12) and y > 0.555:
            return _darker(hair, 0.95)
        if abs(x - 0.5) <= 0.012 and 0.48 <= y <= 0.53:
            return skin_shade
        if style == 2 and math.hypot(x - 0.5, y - 0.14) <= 0.075:
            return hair
        # a hairline that dips toward the temples, with a side parting
        hairline = 0.335 + 0.11 * ((x - 0.5) / 0.2) ** 2 - (0.025 if 0.5 < x < 0.62 else 0)
        if style != 4 and inside_ellipse(x, y, 0.5, 0.40, 0.215, 0.215) and y < min(hairline, 0.47):
            return hair
        if style == 4 and inside_ellipse(x, y, 0.5, 0.40, 0.2, 0.19) and y < min(hairline - 0.03, 0.42):
            return _darker(hair, 1.15) if hair[0] < 60 else hair
        if inside_ellipse(x, y, 0.5, 0.465, 0.19, 0.225):
            # a touch of shade along the jaw
            return skin_shade if not inside_ellipse(x, y, 0.5, 0.455, 0.18, 0.215) and y > 0.5 else skin
        for ex in (0.31, 0.69):
            if math.hypot(x - ex, y - 0.48) <= 0.04:
                return skin_shade
        if style == 1 and inside_ellipse(x, y, 0.5, 0.48, 0.25, 0.3) and y < 0.72:
            return hair
        if style == 3 and math.hypot(x - 0.5, y - 0.37) <= 0.27:
            return hair
        if 0.44 <= x <= 0.56 and 0.6 <= y <= 0.76:
            return skin_shade
        if inside_ellipse(x, y, 0.5, 1.08, 0.38, 0.34):
            # a V collar
            if y < 0.84 and abs(x - 0.5) < (0.84 - y) * 0.9:
                return skin_shade
            return shirt
        return backdrop

    grid = size * supersample
    rows = []
    for py in range(size):
        row = bytearray()
        for px in range(size):
            r = g = b = 0
            for sy in range(supersample):
                for sx in range(supersample):
                    cr, cg, cb = colour_at((px * supersample + sx + 0.5) / grid, (py * supersample + sy + 0.5) / grid)
                    r += cr
                    g += cg
                    b += cb
            n = supersample * supersample
            row += bytes((r // n, g // n, b // n))
        rows.append(row)
    return _png(size, size, rows)
