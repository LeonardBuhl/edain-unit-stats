"""Cuts unit portraits out of the game's texture sheets and saves them as small PNG files.

Handles the block-compressed .dds textures (DXT1/3/5) the game uses for its interface.
"""
import glob, os, re, struct, zlib

SIZE = 80


class Icons:
    def __init__(self, root, game):
        self.images, self.tex, self.saved = {}, {}, {}
        for rel in sorted(game.files):
            if '/mappedimages/' not in rel:
                continue
            cur = None
            for l in game.lines(rel):
                w = l.split()
                if w[0].lower() == 'mappedimage' and len(w) > 1:
                    cur = {}
                    self.images.setdefault(w[1].lower(), cur)
                elif w[0].lower() == 'end':
                    cur = None
                elif cur is not None and '=' in l:
                    k, v = l.split('=', 1)
                    cur[k.strip().lower()] = v.strip()
        bigs = glob.glob(root + '/*.big') + glob.glob(root + '/lang/*.big')
        for p in sorted(bigs, key=lambda p: os.path.relpath(p, root).lower()):
            with open(p, 'rb') as f:
                head = f.read(16)
                if head[:3] != b'BIG':
                    continue
                count, hdr = struct.unpack('>II', head[8:16])
                t, pos = f.read(hdr), 0
                for _ in range(count):
                    off, size = struct.unpack_from('>II', t, pos)
                    end = t.index(b'\0', pos + 8)
                    n = t[pos + 8:end].decode('cp1252', 'replace').replace('\\', '/').lower().rsplit('/', 1)[-1]
                    pos = end + 1
                    if n.endswith('.dds') and size > 128:     # the mod contains a few empty files
                        self.tex.setdefault(n[:-4], (p, off, size))

    def save(self, names, folder):
        """Writes the first usable image of the list; returns its file name without extension, or None."""
        for n in names:
            n = n.split()[0].lower() if n and n.split() else ''
            if n not in self.saved:
                self.saved[n] = None
                px = self.cut(n)
                if px:
                    os.makedirs(folder, exist_ok=True)
                    with open(os.path.join(folder, n + '.png'), 'wb') as f:
                        f.write(png(*shrink(*px)))
                    self.saved[n] = n
            if self.saved[n]:
                return n
        return None

    def cut(self, name):
        im = self.images.get(name)
        if not im or not re.fullmatch(r'[\w\-]+', name):
            return None
        where = self.tex.get(im.get('texture', '').lower().rsplit('.', 1)[0])
        c = {k.lower(): int(v) for k, v in re.findall(r'(\w+)\s*:\s*(-?\d+)', im.get('coords', ''))}
        if not where or len(c) < 4:
            return None
        with open(where[0], 'rb') as f:
            f.seek(where[1])
            d = f.read(where[2])
        if d[:4] != b'DDS ' or d[84:88] not in (b'DXT1', b'DXT3', b'DXT5'):
            return None
        h, w = struct.unpack_from('<II', d, 12)
        sx, sy = w / float(im.get('texturewidth') or w), h / float(im.get('textureheight') or h)
        x0, x1 = round(c['left'] * sx), round(c['right'] * sx)
        y0, y1 = round(c['top'] * sy), round(c['bottom'] * sy)
        flip, (x0, x1), (y0, y1) = x1 < x0, sorted((x0, x1)), sorted((y0, y1))
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        if x1 - x0 < 8 or y1 - y0 < 8:
            return None
        rows = decode(d, w, x0, y0, x1, y1)
        if flip:
            rows = [r[::-1] for r in rows]
        blank = not any(p[3] for r in rows for p in r) or len({p[:3] for r in rows for p in r}) < 5
        return None if blank else (rows, x1 - x0, y1 - y0)


def rgb565(c):
    r, g, b = c >> 11, c >> 5 & 63, c & 31
    return r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2


def decode(d, width, x0, y0, x1, y1):
    """Rows of (r, g, b, a) for a rectangle of the largest mip level."""
    kind, step = d[84:88], 8 if d[84:88] == b'DXT1' else 16
    rows = [[None] * (x1 - x0) for _ in range(y1 - y0)]
    for by in range(y0 // 4, (y1 + 3) // 4):
        for bx in range(x0 // 4, (x1 + 3) // 4):
            p = 128 + (by * ((width + 3) // 4) + bx) * step
            alpha = [255] * 16
            if kind == b'DXT5':
                a, b = d[p], d[p + 1]
                t = [a, b] + ([((7 - i) * a + i * b) // 7 for i in range(1, 7)] if a > b else
                              [((5 - i) * a + i * b) // 5 for i in range(1, 5)] + [0, 255])
                bits = int.from_bytes(d[p + 2:p + 8], 'little')
                alpha = [t[bits >> 3 * i & 7] for i in range(16)]
            elif kind == b'DXT3':
                bits = int.from_bytes(d[p:p + 8], 'little')
                alpha = [(bits >> 4 * i & 15) * 17 for i in range(16)]
            c0, c1, bits = struct.unpack_from('<HHI', d, p + step - 8)
            a, b = rgb565(c0), rgb565(c1)
            if kind != b'DXT1' or c0 > c1:
                pal = [a, b, tuple((2 * i + j) // 3 for i, j in zip(a, b)), tuple((i + 2 * j) // 3 for i, j in zip(a, b))]
            else:
                pal = [a, b, tuple((i + j) // 2 for i, j in zip(a, b)), None]
            for i in range(16):
                x, y = bx * 4 + i % 4 - x0, by * 4 + i // 4 - y0
                if 0 <= x < x1 - x0 and 0 <= y < y1 - y0:
                    c = pal[bits >> 2 * i & 3]
                    rows[y][x] = (*c, alpha[i]) if c else (0, 0, 0, 0)
    return rows


def shrink(rows, w, h):
    """Averages down to at most SIZE pixels, weighting colors by opacity; never enlarges."""
    k = min(1, SIZE / max(w, h))
    tw, th = max(1, round(w * k)), max(1, round(h * k))
    out = bytearray()
    for y in range(th):
        out.append(0)
        ys = range(y * h // th, max(y * h // th + 1, (y + 1) * h // th))
        for x in range(tw):
            px = [rows[j][i] for j in ys for i in range(x * w // tw, max(x * w // tw + 1, (x + 1) * w // tw))]
            s = sum(p[3] for p in px)
            out += bytes([*(sum(p[c] * p[3] for p in px) // s if s else 0 for c in range(3)), s // len(px)])
    return bytes(out), tw, th


def png(raw, w, h):
    """RGBA rows to PNG, trying the two row filters that suit paintings best."""
    n, stride, best = w * 4, w * 4 + 1, None
    for f in (1, 4):
        out, prev = bytearray(), bytes(n)
        for y in range(h):
            row = raw[y * stride + 1:(y + 1) * stride]
            out.append(f)
            for i in range(n):
                a = row[i - 4] if i > 3 else 0
                if f == 1:
                    out.append(row[i] - a & 255)
                else:
                    b, c = prev[i], prev[i - 4] if i > 3 else 0
                    pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                    out.append(row[i] - (a if pa <= pb and pa <= pc else b if pb <= pc else c) & 255)
            prev = row
        z = zlib.compress(bytes(out), 9)
        best = z if best is None or len(z) < len(best) else best
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + chunk(b'IDAT', best) + chunk(b'IEND', b'')
