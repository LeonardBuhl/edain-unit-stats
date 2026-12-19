"""Reader for the data files of SAGE-engine games (BFME2 / RotWK and mods).

Reads .ini/.inc/.str files straight out of the .big archives, resolves
#include, #define and #ADD/#MULTIPLY/... and exposes the parsed blocks.
It never writes to the game folder.
"""
import collections, glob, os, re, struct

TEXT = ('.ini', '.inc', '.str')


def load_files(root):
    """{virtual path: bytes}. The first archive in name order wins; loose files beat archives."""
    out = {}
    for d, _, fs in os.walk(os.path.join(root, 'data')):
        for f in fs:
            if f.lower().endswith(TEXT):
                p = os.path.join(d, f)
                out[os.path.relpath(p, root).replace('\\', '/').lower()] = open(p, 'rb').read()
    bigs = glob.glob(root + '/*.big') + glob.glob(root + '/lang/*.big')
    for b in sorted(bigs, key=lambda p: os.path.relpath(p, root).lower()):
        with open(b, 'rb') as f:
            head = f.read(16)
            if head[:3] != b'BIG':
                continue
            count, hdr = struct.unpack('>II', head[8:16])
            table = f.read(max(0, hdr - 16)) if hdr < 64 << 20 else f.read(64 << 20)
            pos, want = 0, []
            for _ in range(count):
                off, size = struct.unpack_from('>II', table, pos)
                end = table.index(b'\0', pos + 8)
                name = table[pos + 8:end].decode('cp1252', 'replace').replace('\\', '/').lower()
                pos = end + 1
                if name.endswith(TEXT) and name.startswith('data/') and name not in out:
                    want.append((off, size, name))
            for off, size, name in want:
                f.seek(off)
                out[name] = f.read(size)
    return out


COMMENT = re.compile(r';|//')
KV = re.compile(r'\s*([A-Za-z_]\w*)\s*=\s*(.*)')
MODULE = re.compile(r'\s*(Behavior|Body|Draw|ClientUpdate|ClientBehavior)\s*=\s*(\S+)\s*(\S*)', re.I)
OBJECT = re.compile(r'\s*(Object|ChildObject|ObjectReskin)\s+([^\s=]+)(?:\s+([^\s=]+))?\s*$', re.I)
NUMBER = re.compile(r'([-+]?(?:\d+\.?\d*|\.\d+))f?%*')
P = 'data/ini/'


class Module:
    __slots__ = ('kind', 'tag', 'kv')

    def __init__(self, kind, tag=''):
        self.kind, self.tag, self.kv = kind.lower(), tag.lower(), []

    def all(self, key):
        return [v for k, v in self.kv if k == key]

    def get(self, key, default=''):
        """Last value wins, as in the engine."""
        v = self.all(key)
        return v[-1] if v else default

    def words(self, key):
        return [w for v in self.all(key) for w in v.split()]

    def yes(self, key):
        return self.get(key).lower().startswith('yes')


class Game:
    def __init__(self, root):
        self.files = load_files(root)
        self.by_base = collections.defaultdict(list)
        for f in self.files:
            self.by_base[f.rsplit('/', 1)[-1]].append(f)
        self.missing, self.unresolved, self.redefined = collections.Counter(), collections.Counter(), {}
        self.duplicates = []
        self._defines()
        self._strings()
        b = self.blocks
        self.weapons = b('weapon.ini', 'Weapon')
        self.armors = b('armor.ini', 'Armor')
        self.modifiers = b('attributemodifier.ini', 'ModifierList')
        self.buttons = b('commandbutton.ini', 'CommandButton')
        self.sets = b('commandset.ini', 'CommandSet')
        self.upgrades = b('upgrade.ini', 'Upgrade')
        self.levels = b('experiencelevels.ini', 'ExperienceLevel')
        self.powers = b('specialpower.ini', 'SpecialPower')
        self.sciences = b('science.ini', 'Science')
        self.ocls = b('objectcreationlist.ini', 'ObjectCreationList')
        self.players = b('playertemplate.ini', 'PlayerTemplate')
        self._objects()

    # ---- text -------------------------------------------------------------
    def text(self, rel):
        return self.files[rel].decode('cp1252', 'replace').splitlines()

    def lines(self, rel, stack=()):
        if rel in stack:
            return
        for raw in self.text(rel):
            l = COMMENT.split(raw, maxsplit=1)[0].rstrip()
            if not l.strip():
                continue
            m = re.match(r'\s*#include\s+"([^"]+)"', l, re.I)
            if not m:
                yield l
                continue
            q = m[1].replace('\\', '/').lower()
            tries = [os.path.normpath(os.path.join(os.path.dirname(rel), q.lstrip('/'))),
                     os.path.normpath(P + q.lstrip('/'))]
            hit = next((t for t in (x.replace('\\', '/') for x in tries) if t in self.files), None)
            if not hit:
                same = self.by_base.get(q.rsplit('/', 1)[-1], [])
                hit = same[0] if len(same) == 1 else None
            if hit:
                yield from self.lines(hit, stack + (rel,))
            else:
                self.missing[q] += 1

    def _defines(self):
        self.defs = {}
        main = [P + '_gamedata.inc', P + 'gamedata.ini']
        rest = [f for f in sorted(self.files) if f.startswith(P) and f not in main and not f.endswith('.str')]
        for rel in [m for m in main if m in self.files] + rest:
            for raw in self.text(rel):
                m = re.match(r'\s*#define\s+(\S+)\s*(.*)', raw)
                if m:
                    k, v = m[1].upper(), COMMENT.split(m[2], maxsplit=1)[0].strip()
                    if k not in self.defs:
                        self.defs[k] = v
                    elif self.defs[k] != v:
                        self.redefined.setdefault(k, [self.defs[k]]).append(v)

    def _strings(self):
        self.str, cur = {}, None
        for l in self.text('data/lotr.str'):
            l = l.strip()
            if cur and l.startswith('"'):
                self.str.setdefault(cur, l.strip('"'))
                cur = None
            elif ':' in l and ' ' not in l and not l.startswith('//'):
                cur = l.lower()

    def label(self, key):
        s = self.str.get((key or '').split()[0].lower() if key else '')
        if not s:
            return None
        s = re.sub(r'\s*\(\s*&\w\s*\)|\s*\[\s*&\w\s*\]', '', s).replace('&', '')
        s = re.sub(r'\s+', ' ', s.split('\\n')[0]).strip(' :')
        return s or None

    # ---- values -----------------------------------------------------------
    def span(self, s, depth=0):
        """(min, max) of a constant, number, 'Min:a Max:b' or #OP( a b ) expression; None if unknown."""
        if s is None or depth > 25:
            return None
        s = s.strip()
        m = re.match(r'#(MULTIPLY|ADD|SUBTRACT|DIVIDE)\s*\(\s*(.*)\)\s*$', s, re.I)
        if m:
            toks, cur, p = [], '', 0
            for ch in m[2] + ' ':
                p += (ch == '(') - (ch == ')')
                if ch.isspace() and p == 0 and cur and not re.fullmatch(r'#\w+', cur):
                    toks.append(cur)
                    cur = ''
                elif cur or not ch.isspace():
                    cur += ch
            v = [self.num(t, depth + 1) for t in toks]
            if len(v) < 2 or None in v:
                return None
            r, op = v[0], m[1].upper()
            for x in v[1:]:
                if op == 'DIVIDE' and x == 0:
                    return None
                r = r * x if op == 'MULTIPLY' else r + x if op == 'ADD' else r - x if op == 'SUBTRACT' else r / x
            return r, r
        m = re.search(r'Min\s*:\s*(\S+)\s+Max\s*:\s*(\S+)', s, re.I)
        if m:
            a, b = self.num(m[1], depth + 1), self.num(m[2], depth + 1)
            return None if a is None or b is None else (a, b)
        t = s.split()[0] if s else ''
        m = NUMBER.fullmatch(t)
        if m:
            return float(m[1]), float(m[1])
        if t.upper() in self.defs:
            return self.span(self.defs[t.upper()], depth + 1)
        self.unresolved[t] += 1
        return None

    def num(self, s, depth=0):
        r = self.span(s, depth)
        return None if r is None else (r[0] + r[1]) / 2

    def expand(self, s, depth=0):
        """Word list with list-valued macros substituted."""
        out = []
        for t in (s or '').split():
            v = self.defs.get(t.upper())
            out += self.expand(v, depth + 1) if v is not None and depth < 12 and v.upper() != t.upper() else [t]
        return out

    # ---- blocks -----------------------------------------------------------
    def blocks(self, fn, kind):
        """{lower name: Block}; nested sub-blocks (nuggets) are Modules in .subs."""
        # Edain Unchained includes its override files first, so the first definition of a name wins.
        out, cur, sub, self_k = {}, None, None, kind.lower()
        if P + fn not in self.files:
            return out
        for l in self.lines(P + fn):
            w = l.split()
            k0 = w[0].lower()
            if k0 == self_k and len(w) >= 2 and '=' not in l:
                cur, sub = Block(w[1]), None
                if w[1].lower() in out:
                    self.duplicates.append((kind, w[1].lower()))
                else:
                    out[w[1].lower()] = cur
                continue
            if cur is None:
                continue
            if k0 == 'end':
                if sub is not None:
                    sub = None
                else:
                    cur = None
                continue
            m = KV.match(l) or re.match(r'\s*(\d+)\s*=\s*(.*)', l)
            if m:
                (sub or cur).kv.append((m[1].lower(), m[2].strip()))
            elif len(w) == 1 and not w[0].startswith('#'):
                sub = Module(w[0])
                cur.subs.append(sub)
        return out

    def _objects(self):
        self.raw, self._cache = {}, {}
        for rel in sorted(self.files):
            if not rel.startswith(P + 'object/') or not rel.endswith('.ini'):
                continue
            cur = seg = None
            for l in self.lines(rel):
                m = OBJECT.match(l)
                if m and len(l) - len(l.lstrip()) <= 3:
                    cur = Obj(m[2], (m[3] or '').lower() if m[1].lower() != 'object' else '', rel)
                    self.raw[m[2].lower()] = cur
                    seg = None
                    continue
                if cur is None:
                    continue
                m = MODULE.match(l)
                if m:
                    seg = Module(m[2], m[3])
                    cur.mods.append(seg)
                    continue
                w = l.split()
                k0 = w[0].lower()
                if k0 in ('armorset', 'weaponset', 'locomotorset') and '=' not in l:
                    seg = Module(k0)
                    cur.sets.append(seg)
                elif k0 in ('removemodule', 'replacemodule') and len(w) > 1:
                    cur.removed.add(w[1].lower())
                elif k0 == 'end':
                    seg = None
                else:
                    m = KV.match(l)
                    if m:
                        (seg or cur).kv.append((m[1].lower(), m[2].strip()))

    def obj(self, name, seen=()):
        """Object with everything inherited from its parents, or None."""
        n = (name or '').lower()
        if n in self._cache:
            return self._cache[n]
        o = self.raw.get(n)
        if o is None or n in seen:
            return None
        par = self.obj(o.parent, seen + (n,)) if o.parent else None
        r = Obj(o.name, o.parent, o.file)
        r.kind = set(par.kind) if par else set()
        for k, v in o.kv:
            if k == 'kindof':
                t = self.expand(v.upper())
                if t and all(x[0] in '+-' for x in t):
                    for x in t:
                        (r.kind.add if x[0] == '+' else r.kind.discard)(x[1:])
                else:
                    r.kind = {x.lstrip('+-') for x in t}
        if par:
            own = {(m.kind, m.tag) for m in o.mods}
            r.mods = [m for m in par.mods if m.tag not in o.removed and (m.kind, m.tag) not in own] + o.mods
            # a child that declares any armor/weapon set replaces all inherited ones; locomotors per condition
            kinds = {s.kind for s in o.sets if s.kind != 'locomotorset'}
            loco = {s.get('condition').upper() for s in o.sets if s.kind == 'locomotorset'}
            r.sets = [s for s in par.sets if s.kind not in kinds and
                      not (s.kind == 'locomotorset' and s.get('condition').upper() in loco)] + o.sets
            r.kv = par.kv + o.kv
        else:
            r.mods, r.sets, r.kv = list(o.mods), list(o.sets), list(o.kv)
        self._cache[n] = r
        return r


class Block(Module):
    __slots__ = ('name', 'subs')

    def __init__(self, name):
        super().__init__('block')
        self.name, self.subs = name, []


class Obj(Module):
    __slots__ = ('name', 'parent', 'file', 'mods', 'sets', 'removed')

    def __init__(self, name, parent, file):
        super().__init__('object')
        self.name, self.parent, self.file = name, parent, file
        self.mods, self.sets, self.removed = [], [], set()

    def of(self, *kinds):
        return [m for m in self.mods if m.kind in kinds]
