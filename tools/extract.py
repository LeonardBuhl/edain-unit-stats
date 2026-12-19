"""Build docs/data.js for the website from a RotWK + Edain Unchained install.

    python tools/extract.py "C:/path/to/RotWK"

Read-only with respect to the game folder.
"""
import collections, datetime, glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sage
from refpack import Bases
from icons import Icons

ROOT = sys.argv[1] if len(sys.argv) > 1 else sys.exit('usage: python tools/extract.py <game folder>')
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (id, name, player template, upgrade that picks the sub-faction)
ARMIES = [
    ('gondor', 'Gondor', 'factionmen', 'upgrade_selectgondorfaction'),
    ('arnor', 'Arnor', 'factionmen', 'upgrade_arnorfaction'),
    ('belfalas', 'Belfalas', 'factionmen', 'upgrade_goblinfaction'),
    ('rohan', 'Rohan', 'factionrohan', None),
    ('lothlorien', 'Lothlórien', 'factionelves', 'upgrade_clanerebor'),
    ('mirkwood', 'Mirkwood', 'factionelves', 'upgrade_claneisenberge'),
    ('imladris', 'Imladris', 'factionimladris', None),
    ('erebor', 'Erebor', 'factiondwarves', 'upgrade_clanerebor'),
    ('eredluin', 'Ered Luin', 'factiondwarves', 'upgrade_claneredluin'),
    ('ironhills', 'Iron Hills', 'factiondwarves', 'upgrade_claneisenberge'),
    ('isengard', 'Isengard', 'factionisengard', None),
    ('mordor', 'Mordor', 'factionmordor', None),
    ('goblins', 'Misty Mountains', 'factionwild', None),
    ('angmar', 'Angmar', 'factionangmar', None),
    ('harad', 'Harad & Rhûn', 'factionevilmen', None),
]
SIDE_NAME = {'men': 'Men of the West', 'elves': 'Elves', 'dwarves': 'Dwarves'}
FLAGS = ('castleflag', 'campflag', 'expansionplotflag', 'economyplotflag')
NOT_BUILDABLE = 'upgrade_hasdragonnestfiredrake'   # the mod's placeholder for "never available"
STATS = {'ARMOR', 'DAMAGE_MULT', 'DAMAGE_ADD', 'HEALTH', 'HEALTH_MULT', 'SPEED', 'RANGE', 'VISION', 'RATE_OF_FIRE',
         'SPELL_DAMAGE', 'RECHARGE_TIME', 'AUTO_HEAL', 'EXPERIENCE', 'RESIST_FEAR', 'RESIST_TERROR',
         'RESIST_KNOCKBACK', 'INVULNERABLE', 'CRUSH_DECELERATE', 'CRUSHED_DECELERATE'}
SKIP_WS = re.compile(r'HIDDEN|CONTAINED|CONTESTING|PASSENGER|CREATE_A_HERO|RAMPAGE|ONE_RING|^-')

G = sage.Game(ROOT)
BASES = Bases(ROOT, set(G.raw))
PLAYABLE = {p.get('side').split()[0].lower() for p in G.players.values() if p.yes('playableside')}
SUBS = collections.defaultdict(set)
for _, _, p, u in ARMIES:
    if u:
        SUBS[p].add(u)

low = lambda ws: [w.lower() for w in ws]
first = lambda s: (s.split() or [''])[0]
side_of = lambda o: first(o.get('side')).lower()
label_of = lambda o: G.label(o.get('displayname')) if o else None


def r(x, n=3):
    if x is None:
        return None
    x = round(x, n)
    return int(x) if x == int(x) else x


# ---------------------------------------------------------------- command sets
def set_buttons(name):
    c = G.sets.get(name.lower())
    rows = sorted((int(k), v) for k, v in (c.kv if c else []) if k.isdigit() and v)
    return [b for _, v in rows if (b := G.buttons.get(first(v).lower()))]


def command_sets(o, sub=None, others=frozenset()):
    """Names of the command sets an object can have for the given sub-faction, plus loose buttons."""
    sets, extra, replaced = [], [], False
    for m in o.of('commandsetupgrade'):
        t = set(low(m.words('triggeredby')))
        if t & others and not t - others or t & others and m.yes('requiresalltriggers'):
            continue
        if sub and sub in low(m.words('conflictswith')):
            continue
        sets += m.words('commandset')[:1]
        extra += [b for x in m.words('commandbuttons') if (b := G.buttons.get(x.split(':')[0].lower()))]
        replaced |= bool(sub) and t == {sub}
    if not replaced and o.get('commandset'):
        sets.insert(0, first(o.get('commandset')))
    return sets, extra


def command(b):
    return first(b.get('command')).upper()


def reach(player, sub):
    """Everything a (sub-)faction can get at from its base plots: ({object: producer}, {unit: producer}, {hero: producer})."""
    pl = G.players[player]
    side, others = first(pl.get('side')).lower(), SUBS[player] - {sub}
    heroes = pl.words('buildableheroesmp')
    todo, seen = collections.deque(), {}
    units, found = collections.OrderedDict(), collections.OrderedDict()

    def unpack(base, via):
        todo.extend((x, via) for x in BASES.get(base.lower()))

    def castle(o, via):
        for m in o.of('castlebehavior'):
            for v in m.all('castletounpackforfaction'):
                w = v.split()
                if len(w) > 1 and w[0].lower() == side:
                    unpack(w[1], via)

    for f in FLAGS:
        castle(G.obj(f), f)
    while todo:
        n, via = todo.popleft()
        o = None if n in seen else G.obj(n)
        if not o or (side_of(o) in PLAYABLE and side_of(o) != side):
            continue
        seen[n] = via
        castle(o, n)
        for m in o.of('replaceselfupgrade'):
            if not set(low(m.words('triggeredby'))) & others:
                todo.extend((x.lower(), n) for x in m.words('replacewith'))
        sets, extra = command_sets(o, sub, others)
        for bs in [set_buttons(s) for s in sets] + [extra]:
            slot = -1
            for b in bs:
                c, need, target = command(b), set(low(b.words('neededupgrade') + b.words('neededupgradeany'))), first(b.get('object')).lower()
                if c == 'REVIVE':
                    # the nth revive button of a set stands for the nth entry of BuildableHeroesMP
                    if 'ringhero' in b.name.lower():
                        continue
                    slot += 1
                    if 'fake' not in b.name.lower() and NOT_BUILDABLE not in need and not need & others and slot < len(heroes):
                        found.setdefault(heroes[slot].lower(), n)
                    continue
                if NOT_BUILDABLE in need or (need & others and sub not in need):
                    continue
                if c == 'UNIT_BUILD' and target:
                    units.setdefault(target, n)
                    todo.append((target, n))
                elif c in ('DOZER_CONSTRUCT', 'FOUNDATION_CONSTRUCT') and target:
                    todo.append((target, n))
                elif c.startswith('CASTLE_UNPACK') and target:
                    todo.append((target, n))
                    unpack(target, n)
    return seen, units, found


# ---------------------------------------------------------------- filters
FILTERS, FIDX = [], {}


def parse_filter(s):
    t = [x.upper() for x in G.expand(s)]
    mode = next((x for x in t if x in ('ANY', 'ALL', 'NONE')), 'ANY')
    return dict(m=mode, i=sorted({x[1:] for x in t if x[0] == '+'}), e=sorted({x[1:] for x in t if x[0] == '-'}),
                rel=[x for x in t if x in ('ALLIES', 'ENEMIES', 'SAME_PLAYER', 'NEUTRALS', 'NEUTRAL')])


def friendly_only(s):
    """Friendly-fire rules say nothing about damage to enemies."""
    rel = parse_filter(s)['rel']
    return bool(rel) and 'ENEMIES' not in rel and not any(x.startswith('NEUTRAL') for x in rel)


def filter_id(s):
    f = parse_filter(s)
    k = json.dumps([f['m'], f['i'], f['e']])
    if k not in FIDX:
        FIDX[k] = len(FILTERS)
        FILTERS.append([f['m'], f['i'], f['e']])
    return FIDX[k]


def matches(f, o):
    has = lambda x: x in o.kind or x == o.name.upper()
    if any(has(x) for x in f['e']):
        return False
    if f['m'] == 'ALL':
        return True
    return any(has(x) for x in f['i']) if f['i'] or f['m'] == 'NONE' else True


# ---------------------------------------------------------------- weapons, armor, modifiers
WEAPONS, ARMORS, MODS = {}, {}, {}


def nuggets(name, req=(), forb=(), flt=None, depth=0):
    w, out = G.weapons.get(name.lower()), []
    if not w or depth > 4:
        return out
    for s in w.subs:
        q, f = list(req) + low(s.words('requiredupgradenames')), list(forb) + low(s.words('forbiddenupgradenames'))
        sf = s.get('specialobjectfilter') or flt
        if s.kind == 'projectilenugget' and s.get('warheadtemplatename'):
            out += nuggets(first(s.get('warheadtemplatename')), q, f, sf, depth + 1)
        elif s.kind in ('damagenugget', 'dotnugget') and s.get('damage'):
            d = G.num(s.get('damage'))
            if not d or sf and friendly_only(sf):
                continue
            n = dict(d=r(d), t=first(s.get('damagetype')).upper() or 'DEFAULT')
            rad = G.num(s.get('radius')) if s.get('radius') else 0
            if rad:
                n['r'] = r(rad)
            if s.kind == 'dotnugget':
                n['dot'] = [r(G.num(s.get('damageinterval'))), r(G.num(s.get('damageduration')))]
            sc = []
            for v in s.all('damagescalar'):
                m = re.match(r'\s*(#\w+\s*\(.*?\)|\S+)\s*(.*)', v)
                pct = G.num(m[1]) if m else None
                if pct is not None and not friendly_only(m[2]):
                    sc.append([r(pct), filter_id(m[2])])
            if sc:
                n['sc'] = sc
            if sf:
                n['f'] = filter_id(sf)
            if q:
                n['q'] = sorted(set(q))
            if f:
                n['x'] = sorted(set(f))
            if s.get('acceptdamageadd').lower().startswith('no'):
                n['noadd'] = 1
            out.append(n)
    return out


def weapon(name):
    k = name.lower()
    if k not in WEAPONS:
        w = G.weapons.get(k)
        if not w:
            WEAPONS[k] = None
            return None
        v = lambda key: r(G.num(w.get(key))) if w.get(key) else 0
        rl = G.span(w.get('clipreloadtime')) if w.get('clipreloadtime') else (0, 0)
        dl = G.span(w.get('delaybetweenshots')) if w.get('delaybetweenshots') else (0, 0)
        WEAPONS[k] = dict(n=w.name, range=v('attackrange'), min=v('minimumattackrange'), pre=v('preattackdelay'),
                          pt=first(w.get('preattacktype')).upper().rstrip('*'), fire=v('firingduration'),
                          delay=[r(x) for x in dl or (0, 0)], clip=v('clipsize'), reload=[r(x) for x in rl or (0, 0)],
                          melee=int(w.yes('meleeweapon')), dmg=nuggets(k))
    return k if WEAPONS[k] else None


def armor(name):
    k = name.lower()
    if k not in ARMORS:
        a = G.armors.get(k)
        if not a:
            return None
        t = {}
        for v in a.all('armor'):
            w = v.split()
            n = G.num(' '.join(w[1:]))
            if n is not None:
                t[w[0].upper()] = r(n)
        ARMORS[k] = t
    return k


def modifier(name):
    k = name.lower()
    if k not in MODS:
        m = G.modifiers.get(k)
        if not m:
            return None
        rows = []
        for v in m.all('modifier'):
            x = re.match(r'(\S+)\s+(#\w+\s*\(.*\)|\S+)\s*(.*)', v)
            if not x:
                continue
            val, tail = G.num(x[2]), x[3].replace('%', ' ').split()
            if val is not None or x[1].upper() == 'INVULNERABLE':
                raw = x[2]
                while raw.upper() in G.defs:
                    raw = G.defs[raw.upper()]
                if x[1].upper() in ('DAMAGE_MULT', 'HEALTH_MULT', 'SPEED', 'SPELL_DAMAGE') and '%' not in raw + x[3] and 0 < (val or 0) <= 10:
                    val *= 100   # written as a factor instead of a percentage
                types = [t.upper() for t in (G.expand(x[2]) + tail if val is None else tail)]
                rows.append([x[1].upper(), r(val or 0), int('%' in raw or '%' in x[3]), [t for t in types if re.match('[A-Z]', t)]])
        MODS[k] = dict(n=m.name, c=first(m.get('category')).upper(), m=rows,
                       dur=r(G.num(m.get('duration'))) if m.get('duration') else 0,
                       rep=int(m.yes('replaceincategoryiflongest')))
    return k


# ---------------------------------------------------------------- experience
LEVELS = collections.defaultdict(dict)
for lv in G.levels.values():
    rank = G.num(lv.get('rank'))
    if rank is None:
        continue
    row = dict(r=int(rank), xp=r(G.num(lv.get('requiredexperience'))), m=lv.words('attributemodifiers'), u=low(lv.words('upgrades')))
    for t in G.expand(lv.get('targetnames')):
        LEVELS[t.lower()].setdefault(int(rank), row)


def levels(*names):
    for n in names:
        if n and LEVELS.get(n.lower()):
            return [LEVELS[n.lower()][k] for k in sorted(LEVELS[n.lower()])]
    return []


def gained_at(o):
    d = {}
    for l in levels(o.name):
        for u in l['u']:
            d.setdefault(u, l['r'])
    return d


# ---------------------------------------------------------------- upgrades
BUTTON_FOR = {}
for b in G.buttons.values():
    if command(b) in ('OBJECT_UPGRADE', 'PLAYER_UPGRADE') and b.get('upgrade'):
        for u in low(b.words('upgrade')):
            BUTTON_FOR.setdefault(u, b)
POWER_LABEL = {}
for b in G.buttons.values():
    if b.get('specialpower'):
        l = G.label(b.get('textlabel'))
        if l:
            POWER_LABEL.setdefault(first(b.get('specialpower')).lower(), l)


def upgrade_label(u):
    b = BUTTON_FOR.get(u)
    up = G.upgrades.get(u)
    return (b and G.label(b.get('textlabel'))) or (up and G.label(up.get('displayname'))) or None


def trig(m):
    d = dict(t=low(m.words('triggeredby')))
    if m.yes('requiresalltriggers'):
        d['all'] = 1
    if m.get('conflictswith'):
        d['x'] = low(m.words('conflictswith'))
    return d


# ---------------------------------------------------------------- units
def resolve(name):
    """First random build variation that carries a name."""
    o = G.obj(name)
    for v in ([] if not o or label_of(o) else o.words('buildvariations')):
        if label_of(G.obj(v)):
            return G.obj(v)
    return o


def body(o):
    """Combat stats of a single model."""
    d = dict(n=o.name, k=sorted(o.kind))
    for m in o.mods:
        if m.get('maxhealth') and 'body' in m.kind:
            d['hp'] = r(G.num(m.get('maxhealth')))
    for s in o.sets:
        if s.kind == 'locomotorset' and 'SET_NORMAL' in s.get('condition').upper() and s.get('speed'):
            d['speed'] = r(max(0, G.num(s.get('speed')) or 0))   # -1 marks machines that cannot move
    d['as'] = [[[c for c in s.get('conditions').upper().split() if c != 'NONE'], a]
               for s in o.sets if s.kind == 'armorset' and s.get('armor') and (a := armor(first(s.get('armor'))))]
    d['ws'] = []
    for s in o.sets:
        if s.kind != 'weaponset':
            continue
        c = [x for x in s.get('conditions').upper().split() if x != 'NONE']
        if any(SKIP_WS.search(x) for x in c):
            continue
        w = []
        for v in s.all('weapon'):
            t = v.split()
            if len(t) > 1 and t[1].lower() != 'none' and (k := weapon(t[1])):
                w.append([t[0].upper(), k])
        d['ws'].append([c, w])
    d['am'] = [dict(trig(m), m=k) for m in o.of('attributemodifierupgrade') for x in m.words('attributemodifier') if (k := modifier(x))]
    d['au'] = [dict(trig(m), f=first(m.get('armorsetflag')).upper() or 'PLAYER_UPGRADE') for m in o.of('armorupgrade')]
    d['wu'] = [dict(trig(m), f=first(m.get('weaponcondition')).upper() or 'PLAYER_UPGRADE') for m in o.of('weaponsetupgrade')]
    d['g'] = [u for m in o.of('grantupgradecreate') for u in low(m.words('upgradetogrant'))]
    return d


def category(o, horde):
    k = o.kind
    if 'HERO' in k and 'MACHINE' not in k:
        return 'Hero'
    if k & {'SHIP', 'BOAT'}:
        return 'Ship'
    if 'MONSTER' in k:
        return 'Monster'
    if k & {'SIEGEENGINE', 'SIEGE_ENGINE', 'MACHINE', 'SIEGE_LADDER', 'SIEGE_TOWER', 'BATTERING_RAM'}:
        return 'Siege'
    if 'CAVALRY' in k:
        return 'Cavalry'
    hk = horde.kind if horde else set()
    if 'ARCHER' in k | hk:
        return 'Archers'
    if 'PIKEMAN' in k | hk or 'PIKE' in k | hk:
        return 'Pikemen'
    return 'Infantry'


UNITS = collections.OrderedDict()


def unit(name, alias=None):
    o = resolve(name)
    if not o:
        return None
    lab = alias or label_of(o)
    if not lab or o.kind & {'DOZER', 'STRUCTURE', 'HARVESTER'} or re.search(r'porter|worker|egg$|tribut', o.name, re.I):
        return None
    uid = o.name.lower()
    if uid in UNITS:
        return uid
    pay = []
    for m in o.mods:
        if 'hordecontain' in m.kind:
            # a child horde's own contain module replaces the inherited one
            pay = [v.split() for v in m.all('initialpayload') if v.split()] or pay
    mem = []
    for p in pay:
        c = G.num(' '.join(p[1:])) if len(p) > 1 else 1
        mo = resolve(p[0])
        if mo and c:
            mem.append([int(c), mo])
    horde = o if mem else None
    mem = mem or [[1, o]]
    lead = mem[0][1]
    bods = [dict(body(m), c=c, name=label_of(m)) for c, m in mem]
    if not bods[0].get('hp'):
        return None
    val = lambda k: r(G.num(o.get(k))) if o.get(k) else None
    vis = val('visionrange')
    if vis is None and lead.get('visionrange'):
        vis = r(G.num(lead.get('visionrange')))
    u = dict(id=uid, name=lab, cat=category(lead, horde), cost=val('buildcost'), time=val('buildtime'), cp=val('commandpoints'),
             vision=vis, size=sum(b['c'] for b in bods), m=bods, file=o.file.split('object/')[-1])
    # ranks
    lv = levels(lead.name, o.name)
    u['lv'] = [dict(r=l['r'], xp=l['xp'], u=l['u'], m=[k for x in l['m'] if (k := modifier(x))]) for l in lv]
    # purchasable upgrades that matter for the numbers
    relevant = set()
    for b in bods:
        for m in b['am'] + b['au'] + b['wu']:
            relevant |= set(m['t'])
        for _, ws in b['ws']:
            for _, w in ws:
                for n in WEAPONS[w]['dmg']:
                    relevant |= set(n.get('q', [])) | set(n.get('x', []))
    train = {}
    for src in {id(o): o, id(lead): lead}.values():
        for m in src.of('levelupupgrade'):
            for t in low(m.words('triggeredby')):
                train[t] = [int(G.num(m.get('levelstogain')) or 0), int(G.num(m.get('levelcap')) or 99)]
    u['up'], done = [], set()
    for src in (o, lead):
        sets, extra = command_sets(src)
        for b in [b for s in sets for b in set_buttons(s)] + extra:
            for up in low(b.words('upgrade')) if command(b) == 'OBJECT_UPGRADE' else []:
                if up in done or up not in relevant and up not in train or NOT_BUILDABLE in low(b.words('neededupgrade')):
                    continue
                done.add(up)
                g = G.upgrades.get(up)
                e = dict(id=up, name=G.label(b.get('textlabel')) or upgrade_label(up) or up,
                         cost=r(G.num(g.get('buildcost'))) if g and g.get('buildcost') else None)
                if up in train:
                    e['lv'] = train[up]
                u['up'].append(e)
    u['_o'], u['_lead'] = o, lead
    UNITS[uid] = u
    return uid


# ---------------------------------------------------------------- buffs
BUFFS, BUFF_KEY = [], {}


MULT = {'DAMAGE_MULT', 'HEALTH_MULT', 'SPEED', 'RATE_OF_FIRE', 'SPELL_DAMAGE', 'RECHARGE_TIME', 'EXPERIENCE',
        'CRUSH_DECELERATE', 'CRUSHED_DECELERATE'}


def useful(k):
    return k and any(x[0] in STATS and (x[0] == 'INVULNERABLE' or x[1] != (100 if x[0] in MULT else 0)) for x in MODS[k]['m'])


def friendly(f, enemy=False):
    return not enemy and not ('ENEMIES' in f['rel'] and not {'ALLIES', 'SAME_PLAYER'} & set(f['rel']))


def own_labels(o):
    """{upgrade: button text} for upgrades the object can buy itself. Many upgrades are reused internally
    for unrelated things, so a label found elsewhere would be misleading."""
    sets, extra = command_sets(o)
    return {u: l for b in [b for s in sets for b in set_buttons(s)] + extra
            if command(b) in ('OBJECT_UPGRADE', 'PLAYER_UPGRADE') and (l := G.label(b.get('textlabel'))) for u in low(b.words('upgrade'))}


def condition(m, known, gained, labels):
    """(level, text, clear?) that has to hold for a triggered module; None if it can never trigger."""
    t = low(m.words('triggeredby') + m.words('upgraderequired'))
    every = m.yes('requiresalltriggers')
    if not t or (set(t) & known and not every):
        return 0, None, True
    t = [x for x in t if x not in known]
    if not t:
        return 0, None, True
    if NOT_BUILDABLE in t and (len(t) == 1 or every):
        return None
    lv = [gained[x] for x in t if x in gained]
    rest = [x for x in t if x not in gained]
    if lv and (not rest or not every):
        return (max(lv) if every else min(lv)), None, True
    names = [labels.get(x) for x in rest]
    ok = all(names) if every else any(names)
    return (max(lv) if lv else 0), ', '.join(dict.fromkeys(n for n in names if n) if ok else rest), ok


def power_level(o, tmpl, gained):
    """Rank at which a hero's power unlocks."""
    lv = [gained[t] for m in o.of('unpausespecialpowerupgrade') if tmpl in low(m.words('specialpowertemplate'))
          for t in low(m.words('triggeredby')) if t in gained]
    return min(lv) if lv else 0


def weapon_effects(name, depth=0):
    w = G.weapons.get(name.lower())
    if not w or depth > 3:
        return
    rel = set(w.get('radiusdamageaffects').upper().split())
    for s in w.subs:
        if s.kind == 'attributemodifiernugget':
            f = parse_filter(s.get('specialobjectfilter') or 'ANY')
            if {'ALLIES', 'SAME_PLAYER'} & set(f['rel']) or (not f['rel'] and 'ALLIES' in rel and 'ENEMIES' not in rel):
                if friendly(f):
                    for x in s.words('attributemodifier'):
                        yield x, f, G.num(s.get('radius')) if s.get('radius') else 0
        elif s.kind == 'projectilenugget':
            yield from weapon_effects(first(s.get('warheadtemplatename')), depth + 1)


def aura_effects(o, known, gained):
    """(modifier, filter, range, condition, allow self) for every friendly aura module."""
    labels = own_labels(o)
    for m in o.of('attributemodifierauraupdate'):
        f = parse_filter(m.get('objectfilter') or 'ANY')
        if m.get('bonusname') and friendly(f, m.yes('targetenemy')):
            c = (0, None, True) if m.yes('startsactive') and not m.get('triggeredby') else condition(m, known, gained, labels)
            yield first(m.get('bonusname')), f, G.num(m.get('range')) if m.get('range') else 0, c, m.yes('allowself')
    for m in o.of('passiveareaeffectbehavior'):
        f = parse_filter(m.get('allowfilter') or 'ANY')
        if m.get('modifiername') and friendly(f):
            yield first(m.get('modifiername')), f, G.num(m.get('effectradius')) if m.get('effectradius') else 0, condition(m, known, gained, labels), False


def ocl_effects(name, known, depth=0):
    """Friendly modifiers spread by whatever an ObjectCreationList puts on the map."""
    c = G.ocls.get(name.lower())
    if not c or depth > 2:
        return
    for s in c.subs:
        for n in dict.fromkeys(low(s.words('objectnames'))):
            o = G.obj(n)
            if not o:
                continue
            got = known | {u for m in o.of('grantupgradecreate') for u in low(m.words('upgradetogrant'))}
            for x, f, rng, cond, _ in aura_effects(o, got, {}):
                if cond and cond[0] == 0 and not cond[1] and cond[2]:
                    yield x, f, rng
            for m in o.mods:
                for v in m.words('weapon') + m.words('deathweapon') + m.words('startingweapon'):
                    yield from weapon_effects(v)
                for v in m.words('ocl') + m.words('creationlist') if 'specialpower' not in m.kind else []:
                    yield from ocl_effects(v, known, depth + 1)


def power_effects(o, known, only=None):
    """(power, modifier, filter or None for 'self', range) of special-power modules."""
    for m in o.mods:
        p = first(m.get('specialpowertemplate')).lower()
        if not p or (only is not None and p not in only):
            continue
        if m.get('attributemodifier') and 'specialpower' in m.kind and not m.yes('targetenemy'):
            f = parse_filter(m.get('attributemodifieraffects') or 'ANY')
            rng = G.num(m.get('attributemodifierrange')) if m.get('attributemodifierrange') else 0
            for x in m.words('attributemodifier')[:1]:
                if rng and friendly(f):
                    yield p, x, f, rng
                if m.yes('attributemodifieraffectsself') or not rng:
                    yield p, x, None, 0
        if m.get('triggerattributemodifier'):
            yield p, first(m.get('triggerattributemodifier')), None, 0
        if m.kind == 'oclspecialpower' and m.get('ocl'):
            for x, f, rng in ocl_effects(first(m.get('ocl')), known):
                yield p, x, f, rng


def add_buff(army, kind, src, name, mod, flt, rng, lvl=0, cond=None, clear=True, own=None, allow_self=False, ups=()):
    k = modifier(mod) if mod else None
    if mod and not useful(k):
        return
    key = (kind, src, name, k, tuple(flt['i'] + ['-'] + flt['e']) if flt else own, cond, tuple(ups))
    if key in BUFF_KEY:
        b = BUFFS[BUFF_KEY[key]]
        b['_a'].add(army)
        b['lvl'] = min(b['lvl'], lvl)
        b['range'] = max(b['range'], r(rng or 0))
        return
    BUFF_KEY[key] = len(BUFFS)
    BUFFS.append(dict(kind=kind, src=src, name=name, mod=k, range=r(rng or 0), lvl=lvl, cond=cond, sure=int(clear), up=list(ups),
                      _f=flt, _own=own, _self=allow_self, _a={army}))


def sources(army, names, kind, known):
    for n, lab in names:
        o = resolve(n)
        lab = lab or label_of(o)
        if not o or not lab:
            continue
        gained = gained_at(o)
        kn = known | {u for m in o.of('grantupgradecreate') for u in low(m.words('upgradetogrant'))}
        for x, f, rng, c, slf in aura_effects(o, kn, gained):
            if c:
                add_buff(army, kind, lab, 'Leadership / aura', x, f, rng, c[0], c[1], c[2], own=o.name.lower(), allow_self=slf)
        if kind != 'building':
            for p, x, f, rng in power_effects(o, kn):
                if p in POWER_LABEL:
                    add_buff(army, kind, lab, POWER_LABEL[p], x, f, rng, power_level(o, p, gained), own=o.name.lower(), allow_self=f is None)


def spells(army, player, sub, known):
    pl = G.players[player]
    cs = first(pl.get('purchasesciencecommandsetmp')) or first(pl.get('purchasesciencecommandset'))
    for v in pl.all('purchasesciencecommandsetupgrade'):
        w = v.split()
        if sub and len(w) > 2 and w[1].lower() == sub:
            cs = w[2]
    book, out = G.obj(first(pl.get('spellbookmp'))), []
    for b in set_buttons(cs):
        sci, lab = set(low(b.words('science'))), G.label(b.get('textlabel'))
        if command(b) != 'PURCHASE_SCIENCE' or not sci or not lab or 'science_empty' in sci:
            continue
        out.append(lab)
        powers = {n for n, p in G.powers.items() if sci & set(low(p.words('requiredsciences')))}
        for p, x, f, rng in power_effects(book, known, powers):
            if f:
                add_buff(army, 'spell', lab, lab, x, f, rng)
        ups = sorted({u for m in book.of('playerupgradespecialpower') if first(m.get('specialpowertemplate')).lower() in powers
                      for u in low(m.words('upgradename'))})
        s = [G.sciences[x] for x in sci if x in G.sciences]
        ups += sorted({u for x in s for u in low(x.words('grantsupgrade') + x.words('upgrade'))})
        if ups:
            add_buff(army, 'spell', lab, lab, None, None, 0, ups=ups)
    return out


# ---------------------------------------------------------------- assemble
def build():
    armies, reached = [], collections.defaultdict(set)
    for aid, name, player, sub in ARMIES:
        pl = G.players[player]
        side = first(pl.get('side')).lower()
        known = set(low(pl.words('initialupgrades'))) | ({sub} if sub else set())
        seen, units, heroes = reach(player, sub)
        ids, labels = [], set()
        for n in list(units) + list(heroes):
            o = resolve(n)
            lab = label_of(o)
            if not o or not lab or 'createahero' in n or n.endswith('_ai') or lab in labels or (n not in heroes and side_of(o) in PLAYABLE and side_of(o) != side):
                continue
            uid = unit(n)
            if uid:
                labels.add(lab)
                ids.append(uid)
        for uid in list(ids):
            u = UNITS[uid]
            if u['cat'] != 'Hero':
                continue
            for m in u['_o'].of('togglemountedspecialabilityupdate'):
                mo = G.obj(first(m.get('mountedtemplate')))
                if mo and mo.name.lower() != uid:
                    other = label_of(mo)
                    fast = (body(mo).get('speed') or 0) >= 1.25 * (u['m'][0].get('speed') or 1)
                    tag = f"{u['name']} ({'mounted' if fast else 'other form'})"
                    if other and other != label_of(u['_o']):
                        tag = other
                    if tag not in labels and (x := unit(mo.name, tag)):
                        labels.add(tag)
                        ids.append(x)
                        if UNITS[x]['cost'] is None:
                            UNITS[x]['cost'] = u['cost']
        reached[side] |= labels
        armies.append(dict(id=aid, name=name, side=side, known=sorted(known), units=ids, _p=(player, sub, seen)))
    # units that only special buildings / captured plots can recruit
    used = set()
    for n in list(G.raw):
        used |= set(low(command_sets(G.obj(n))[0]))
    for side in dict.fromkeys(a['side'] for a in armies):
        mine, ids, labels = [a for a in armies if a['side'] == side], [], set(reached[side])
        for h in G.players[mine[0]['_p'][0]].words('buildableheroesmp'):
            lab = label_of(resolve(h))
            if lab and lab not in labels and 'createahero' not in h.lower() and (uid := unit(h)):
                labels.add(lab)
                ids.append(uid)
        for cs in sorted(used):
            for b in set_buttons(cs):
                o = resolve(first(b.get('object'))) if command(b) == 'UNIT_BUILD' else None
                lab = label_of(o)
                if lab and side_of(o) == side and lab not in labels and not re.search(r'_ai$|noupgrade|_for_?ai', o.name, re.I):
                    uid = unit(o.name)
                    if uid:
                        labels.add(lab)
                        ids.append(uid)
        if len(mine) == 1:
            mine[0]['special'] = ids
        elif ids:
            armies.append(dict(id=side + '_special', name=SIDE_NAME[side] + ': special recruits', side=side,
                               known=sorted(set.intersection(*(set(a['known']) for a in mine))), units=[], special=ids, of=[a['id'] for a in mine]))
    # buffs
    for a in armies:
        if 'of' in a:
            continue
        player, sub, seen = a['_p']
        known = set(a['known'])
        us = a['units'] + a.get('special', [])
        sources(a['id'], [(UNITS[u]['_o'].name, UNITS[u]['name']) for u in us if UNITS[u]['cat'] == 'Hero'], 'hero', known)
        sources(a['id'], [(n, UNITS[u]['name']) for u in us if UNITS[u]['cat'] != 'Hero' for n in sorted({UNITS[u]['_o'].name, UNITS[u]['_lead'].name})], 'unit', known)
        sources(a['id'], [(n, None) for n in seen if 'STRUCTURE' in G.obj(n).kind], 'building', known)
        a['spells'] = spells(a['id'], player, sub, known)
    used_buffs = set()
    for a in armies:
        pool = set(a.get('of', [a['id']]))
        for uid in a['units'] + a.get('special', []):
            u = UNITS[uid]
            trig_all = {t for b in u['m'] for m in b['am'] + b['au'] + b['wu'] for t in m['t']} | \
                       {q for b in u['m'] for _, ws in b['ws'] for _, w in ws for n in WEAPONS[w]['dmg'] for q in n.get('q', []) + n.get('x', [])}
            got = u.setdefault('b', [])
            for i, b in enumerate(BUFFS):
                if not b['_a'] & pool or i in got:
                    continue
                own = b['_own'] in (uid, u['_lead'].name.lower())
                if b['_f'] is None:
                    ok = set(b['up']) & trig_all if b['up'] else own
                else:
                    # a few units wide means "only the caster"
                    near = not own and b['kind'] in ('hero', 'unit') and b['range'] <= 5
                    ok = (b['_self'] or not own) and not near and (matches(b['_f'], u['_lead']) or u['_o'] is not u['_lead'] and matches(b['_f'], u['_o']))
                if ok and not any(all(BUFFS[j][x] == b[x] for x in ('kind', 'src', 'name', 'mod', 'lvl', 'cond', 'up')) and BUFFS[j]['_a'] >= b['_a'] for j in got):
                    got.append(i)
                    used_buffs.add(i)
    # compact output
    ix = {old: new for new, old in enumerate(sorted(used_buffs))}
    refs = {x for f in FILTERS for x in f[1] + f[2]}
    live_ids = {x for a in armies for x in a['units'] + a.get('special', [])}
    live = {k: u for k, u in UNITS.items() if k in live_ids}
    pictures, folder = Icons(ROOT, G), os.path.join(HERE, 'docs', 'icons')
    for old in glob.glob(folder + '/*.png'):
        os.remove(old)
    for u in live.values():
        u['b'] = [ix[i] for i in u['b']]
        for b in u['m']:
            b['k'] = [k for k in b['k'] if k in refs]
        # portrait first, then the button in the unit's own files, then the button that recruits it
        o, lead = u['_o'], u['_lead']
        recruit = [b.get('buttonimage') for b in G.buttons.values() if o.name.lower() in low(b.words('object'))]
        icon = pictures.save([o.get('selectportrait'), lead.get('selectportrait'), o.get('buttonimage'), lead.get('buttonimage'), *recruit], folder)
        if icon:
            u['ic'] = icon
        del u['_o'], u['_lead']
    for a in armies:
        a.pop('_p', None)
        a.pop('spells', None)
    buffs = [dict({k: v for k, v in BUFFS[i].items() if k[0] != '_'}, a=sorted(BUFFS[i]['_a'])) for i in sorted(used_buffs)]
    cap = 75
    for l in G.lines('data/ini/gamedata.ini'):
        m = sage.KV.match(l)
        if m and m[1].lower() == 'attributemodifierarmormaxbonus':
            cap = G.num(m[2])
    modfile = max((f for f in os.listdir(ROOT) if 'unchained' in f.lower() and f.endswith('.big')),
                  key=lambda f: os.path.getmtime(os.path.join(ROOT, f)))
    need_mods = {b['mod'] for b in buffs} | {m for u in live.values() for l in u['lv'] for m in l['m']} | \
                {m['m'] for u in live.values() for b in u['m'] for m in b['am']}
    need_w = {w for u in live.values() for b in u['m'] for _, ws in b['ws'] for _, w in ws}
    return dict(meta=dict(mod='Edain Unchained', files=datetime.date.fromtimestamp(os.path.getmtime(os.path.join(ROOT, modfile))).isoformat(), cap=cap),
                armies=armies, units=live, weapons={k: v for k, v in WEAPONS.items() if k in need_w}, armors=ARMORS,
                mods={k: v for k, v in MODS.items() if k in need_mods}, buffs=buffs, filters=FILTERS)


if __name__ == '__main__':
    data = build()
    out = os.path.join(HERE, 'docs', 'data.js')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('window.DATA=' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ';\n')
    for a in data['armies']:
        c = collections.Counter(data['units'][u]['cat'] for u in a['units'] + a.get('special', []))
        print(f"{a['name']:34} {len(a['units']):3} + {len(a.get('special', [])):2} special  {dict(c)}")
    print('units', len(data['units']), 'buffs', len(data['buffs']), 'weapons', len(data['weapons']), 'KB', os.path.getsize(out) // 1024)
