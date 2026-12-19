"""Base layouts (.bse) -> names of the objects placed in them."""
import glob, os, re, struct


def unpack(d):
    i = 2 + (4 if d[0] & 0x80 else 3) * (2 if d[0] & 1 else 1)
    out = bytearray()
    while True:
        a = d[i]
        if a < 0x80:
            b = d[i + 1]; i += 2
            lit, off, n = a & 3, ((a & 0x60) << 3) + b + 1, ((a >> 2) & 7) + 3
        elif a < 0xC0:
            b, c = d[i + 1], d[i + 2]; i += 3
            lit, off, n = b >> 6, ((b & 0x3f) << 8) + c + 1, (a & 0x3f) + 4
        elif a < 0xE0:
            b, c, e = d[i + 1:i + 4]; i += 4
            lit, off, n = a & 3, ((a & 0x10) << 12) + (b << 8) + c + 1, ((a & 0xC) << 6) + e + 5
        elif a < 0xFC:
            i += 1; lit = ((a & 0x1f) << 2) + 4
            out += d[i:i + lit]; i += lit
            continue
        else:
            i += 1
            return bytes(out + d[i:i + (a & 3)])
        out += d[i:i + lit]; i += lit
        for _ in range(n):
            out.append(out[-off])


class Bases:
    """Lazy {base name: [object names]}; decoding all layouts up front would take most of a minute."""

    def __init__(self, root, known):
        self.known, self.where, self.done = known, {}, {}
        for p in sorted(glob.glob(root + '/*.big'), key=lambda p: os.path.basename(p).lower()):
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
                    if n.endswith('.bse'):
                        self.where.setdefault(n[:-4], (p, off, size))

    def get(self, name):
        if name not in self.done:
            self.done[name] = []
            if name in self.where:
                p, off, size = self.where[name]
                with open(p, 'rb') as f:
                    f.seek(off)
                    d = f.read(size)
                if d[:4] == b'EAR\0':
                    d = unpack(d[8:])
                names = {x.decode().lower() for x in re.findall(rb'[A-Za-z_]\w{3,}', d)}
                self.done[name] = sorted(names & self.known)
        return self.done[name]
