"""Minimal PNG reader / writer (standard library only), shared by make_app_icons.py and the site tests."""
import struct, zlib


def decode_png(data):
    """(width, height, [(r, g, b, a)]) of an 8-bit, non-interlaced RGB / RGBA PNG."""
    pos, idat = 8, b""
    while pos < len(data):
        n, kind = int.from_bytes(data[pos:pos + 4], "big"), data[pos + 4:pos + 8]
        if kind == b"IHDR":
            w, h = int.from_bytes(data[pos + 8:pos + 12], "big"), int.from_bytes(data[pos + 12:pos + 16], "big")
            depth, ctype, _, _, interlace = data[pos + 16:pos + 21]
        elif kind == b"IDAT":
            idat += data[pos + 8:pos + 8 + n]
        pos += 12 + n
    assert depth == 8 and ctype in (2, 6) and not interlace, "expected 8-bit non-interlaced RGB(A)"
    c = 3 if ctype == 2 else 4
    raw, prev, px = zlib.decompress(idat), bytearray(w * c), []
    for y in range(h):
        o = y * (w * c + 1)
        f, row = raw[o], bytearray(raw[o + 1:o + 1 + w * c])
        for i in range(w * c):
            a, b, d = (row[i - c] if i >= c else 0), prev[i], (prev[i - c] if i >= c else 0)
            if f == 1: row[i] = (row[i] + a) & 255
            elif f == 2: row[i] = (row[i] + b) & 255
            elif f == 3: row[i] = (row[i] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pd = abs(b - d), abs(a - d), abs(a + b - 2 * d)
                row[i] = (row[i] + (a if pa <= pb and pa <= pd else b if pb <= pd else d)) & 255
        px += [(*row[i:i + 3], row[i + 3] if c == 4 else 255) for i in range(0, w * c, c)]
        prev = row
    return w, h, px


def encode_png(w, h, px):
    """8-bit RGB PNG bytes from w * h (r, g, b) tuples."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\0" + bytes(v for p in px[y * w:(y + 1) * w] for v in p) for y in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
