(function () {
  'use strict';
  const D = window.DATA, C = window.Calc, $ = id => document.getElementById(id);
  const ARMY = Object.fromEntries(D.armies.map(a => [a.id, a]));
  const rosterOf = a => a.units.concat(a.special || []);
  const CATS = ['Infantry', 'Pikemen', 'Archers', 'Cavalry', 'Hero', 'Monster', 'Siege', 'Ship'];
  const CAT_LABEL = { Hero: 'Heroes', Monster: 'Monsters', Ship: 'Ships' };
  const MAX = 4;

  const DMG = {
    DEFAULT: 'Other', SLASH: 'Sword', PIERCE: 'Arrow', SPECIALIST: 'Pike', CRUSH: 'Trample', CAVALRY: 'Cavalry', SIEGE: 'Siege',
    FLAME: 'Fire', FROST: 'Frost', MAGIC: 'Magic', HERO: 'Hero', HERO_RANGED: 'Hero ranged', CAVALRY_RANGED: 'Cavalry ranged',
    STRUCTURAL: 'Structural', CHOP: 'Axe', URUK: 'Uruk', WATER: 'Water', REFLECTED: 'Reflected'
  };
  const dmgName = t => DMG[t] || t.toLowerCase().replace(/_/g, ' ').replace(/^./, c => c.toUpperCase());
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const num = (v, d) => v == null || !isFinite(v) ? '–' : v.toLocaleString('en', { maximumFractionDigits: d == null ? (Math.abs(v) < 10 ? 1 : 0) : d });

  // ---------------------------------------------------------------- state
  let cols = [];
  const fresh = (army, unit) => ({ army, unit, rank: 1, ups: new Set(), buffs: new Set(), mode: '' });
  const U = c => D.units[c.unit];
  const buffsOf = c => {
    const pool = ARMY[c.army].of || [c.army];
    return U(c).b.filter(i => D.buffs[i].a.some(x => pool.includes(x)));
  };
  const known = c => ({ rank: c.rank, ups: c.ups, buffs: c.buffs, mode: c.mode, known: ARMY[c.army].known });
  const raw = c => ({ rank: 1, ups: new Set(), buffs: new Set(), mode: c.mode, known: ARMY[c.army].known });

  let saving;
  function save() {   // browsers refuse too many address changes in a row
    clearTimeout(saving);
    saving = setTimeout(writeHash, 150);
  }
  function writeHash() {
    const h = cols.map(c => [c.army, c.unit, c.rank, [...c.ups].map(u => U(c).up.findIndex(x => x.id === u)).join('.'),
      [...c.buffs].map(i => U(c).b.indexOf(i)).join('.'), encodeURIComponent(c.mode)].join('~')).join('|');
    history.replaceState(null, '', '#' + h);
  }
  function load() {
    const out = [];
    for (const part of location.hash.slice(1).split('|')) {
      const [army, unit, rank, ups, buffs, mode] = part.split('~');
      if (!ARMY[army] || !rosterOf(ARMY[army]).includes(unit)) continue;
      const c = fresh(army, unit), u = D.units[unit], ix = s => (s || '').split('.').filter(Boolean).map(Number);
      c.rank = Math.max(1, Math.min(+rank || 1, maxRank(u)));
      ix(ups).forEach(i => u.up[i] && c.ups.add(u.up[i].id));
      ix(buffs).forEach(i => u.b[i] != null && c.buffs.add(u.b[i]));
      c.mode = modes(u).includes(decodeURIComponent(mode || '')) ? decodeURIComponent(mode || '') : '';
      out.push(c);
    }
    return out.slice(0, MAX);
  }

  const maxRank = u => u.lv.length ? u.lv[u.lv.length - 1].r : 1;
  function modes(u) {
    const list = new Set(['']);
    u.m[0].ws.forEach(([c, w]) => {
      const m = c.filter(x => !x.startsWith('PLAYER_UPGRADE') && !u.m[0].wu.some(k => k.f === x)).join(' ');
      if (w.length) list.add(m);
    });
    return [...list];
  }
  const modeName = m => !m ? 'Standard' : m.split(' ').map(x => ({
    WEAPONSET_TOGGLE_1: 'Switched weapon', WEAPONSET_TOGGLE_2: 'Second switched weapon', MOUNTED: 'Mounted', CLOSE_RANGE: 'Close range',
    WEAPONSET_HERO_MODE: 'Ability active'
  }[x] || x.toLowerCase().replace(/_/g, ' '))).join(', ');

  // Decorative: the unit's name always stands next to it.
  const icon = u => u.ic ? `<img class="ic" src="icons/${u.ic}.png" alt="" width="80" height="80" loading="lazy">` : `<span class="ic" aria-hidden="true">${esc(u.name[0])}</span>`;

  // ---------------------------------------------------------------- describing buffs
  const pctd = v => (v > 100 ? '+' : '−') + num(Math.abs(v - 100), 0) + '%';
  const sign = v => (v < 0 ? '−' : '+') + num(Math.abs(v));
  function describe(key) {
    return D.mods[key].m.map(([t, v, pct, types]) => {
      const on = types.length ? ' (' + types.slice(0, 4).map(dmgName).join(', ') + (types.length > 4 ? ' …' : '') + ')' : '';
      const p = pct ? '%' : '';
      switch (t) {
        case 'ARMOR': return (v >= 100 ? 'maximum armor bonus' : sign(v) + '% armor') + on;
        case 'DAMAGE_MULT': return v === 100 ? '' : (v === 0 ? 'no damage' : pctd(v) + ' damage') + on;
        case 'DAMAGE_ADD': return sign(v) + p + ' damage' + on;
        case 'HEALTH': return sign(v) + ' health';
        case 'HEALTH_MULT': return v === 100 ? '' : pctd(v) + ' health';
        case 'SPEED': return v === 100 ? '' : pctd(v) + ' speed';
        case 'RATE_OF_FIRE': return v === 100 ? '' : pctd(v) + ' attack speed';
        case 'SPELL_DAMAGE': return v === 100 ? '' : pctd(v) + ' spell damage';
        case 'RANGE': return sign(v) + '% range';
        case 'VISION': return sign(v) + '% vision';
        case 'AUTO_HEAL': return sign(v) + ' healing';
        case 'EXPERIENCE': return v === 100 ? '' : v === 0 ? 'no experience' : pctd(v) + ' experience';
        case 'RECHARGE_TIME': return v === 100 ? '' : pctd(v) + ' ability cooldown';
        case 'RESIST_FEAR': return v ? num(v) + '% fear resistance' : '';
        case 'RESIST_TERROR': return v ? num(v) + '% terror resistance' : '';
        case 'RESIST_KNOCKBACK': return v ? num(v) + '% knockback resistance' : '';
        case 'INVULNERABLE': return 'immune' + (on || ' to some damage');
        default: return '';
      }
    }).filter(Boolean).join(', ');
  }

  // Walls, gates and stairs usually give the same bonus: show them as one option.
  function buffGroups(c) {
    const groups = { hero: new Map(), spell: new Map(), unit: new Map(), building: new Map() };
    for (const i of buffsOf(c)) {
      const b = D.buffs[i];
      const key = b.kind === 'building' ? [b.mod, b.cond, b.lvl].join() : String(i);
      const g = groups[b.kind];
      if (g.has(key)) { const e = g.get(key); if (!e.src.includes(b.src)) e.src.push(b.src); } else g.set(key, { i, src: [b.src] });
    }
    return groups;
  }

  // ---------------------------------------------------------------- compare view
  function unitOptions(armyId, sel) {
    const a = ARMY[armyId];
    const group = (title, ids) => ids.length ? `<optgroup label="${esc(title)}">` + ids.map(id =>
      `<option value="${id}"${id === sel ? ' selected' : ''}>${esc(D.units[id].name)}</option>`).join('') + '</optgroup>' : '';
    return CATS.map(k => group(CAT_LABEL[k] || k, a.units.filter(id => D.units[id].cat === k))).join('') +
      group('Special recruits', a.special || []);
  }

  const signature = x => JSON.stringify([x.hp, x.speed, x.vision, x.heal, x.armorId, x.armorBonus, x.armorBy, [...x.immune], x.other, x.weapons]);
  function idle(c, x, res) {   // does switching this upgrade change any number on the page?
    const ups = new Set(c.ups);
    if (!ups.delete(x.id)) ups.add(x.id);
    return !x.lv && signature(C.compute(U(c), { ...known(c), ups })) === signature(res);
  }
  function controls(c, n, res) {
    const u = U(c), top = maxRank(u), eff = C.effectiveRank(u, known(c)), ms = modes(u), groups = buffGroups(c);
    const opt = (kind, id, on, title, sub, off) => `<label class="opt${off ? ' off' : ''}"><input type="checkbox" data-c="${n}" data-k="${kind}" value="${esc(id)}"${on ? ' checked' : ''}><span>${title}${sub ? `<small>${sub}</small>` : ''}</span></label>`;
    const rows = (title, map) => map.size ? `<h4>${title}</h4>` + [...map.values()].map(({ i, src }) => {
      const b = D.buffs[i], own = b.kind === 'unit' || b.kind === 'hero' ? b.src : '';
      const name = b.kind === 'spell' ? b.name : b.kind === 'building' ? src.join(', ') :
        b.name === 'Leadership / aura' ? own + ': leadership' : own + ': ' + b.name;
      const bits = [b.mod ? describe(b.mod) : 'unlocks the upgrade effects of this unit'];
      if (b.lvl > 1) bits.push('from rank ' + b.lvl);
      if (b.cond) bits.push((b.sure ? 'needs ' : 'special condition: ') + b.cond);
      return opt('buff', i, c.buffs.has(i), esc(name), esc(bits.filter(Boolean).join('; ')), c.buffs.has(i) && b.mod && res.dropped.has(b.mod));
    }).join('') : '';
    const list = rows('Heroes', groups.hero) + rows('Spells', groups.spell) + rows('Units', groups.unit) + rows('Buildings', groups.building);
    const total = Object.values(groups).reduce((s, g) => s + g.size, 0);
    return `<div class="ctl">
      <div class="who">${icon(u)}<h3>${esc(u.name)}</h3></div>
      <label class="field">Army<select data-c="${n}" data-k="army">${D.armies.map(a => `<option value="${a.id}"${a.id === c.army ? ' selected' : ''}>${esc(a.name)}</option>`).join('')}</select></label>
      <label class="field">Unit<select data-c="${n}" data-k="unit">${unitOptions(c.army, c.unit)}</select></label>
      <label class="field">Rank<select data-c="${n}" data-k="rank"${top < 2 ? ' disabled' : ''}>${Array.from({ length: top }, (_, i) =>
        `<option value="${i + 1}"${i + 1 === eff ? ' selected' : ''}>${i + 1}</option>`).join('')}</select></label>
      ${ms.length > 1 ? `<label class="field">Weapon mode<select data-c="${n}" data-k="mode">${ms.map(m => `<option value="${esc(m)}"${m === c.mode ? ' selected' : ''}>${esc(modeName(m))}</option>`).join('')}</select></label>` : ''}
      ${u.up.length ? `<div>${u.up.map(x => opt('up', x.id, c.ups.has(x.id), esc(x.name), [x.cost ? 'Costs ' + num(x.cost) : '', x.lv ? `raises rank to ${Math.min(x.lv[1], 1 + x.lv[0])}` : '', idle(c, x, res) ? 'no effect on the stats listed here' : ''].filter(Boolean).join('; '))).join('')}</div>` : '<span class="none">No purchasable upgrades</span>'}
      ${total ? `<details data-n="${n}"${open[n] ? ' open' : ''}><summary>Buffs (${c.buffs.size} of ${total} active)</summary><div class="opts">${list}</div></details>` : '<span class="none">No buffs found</span>'}
      <div class="row"><button type="button" data-c="${n}" data-a="raw">Raw stats</button>
      ${u.up.length ? `<button type="button" data-c="${n}" data-a="full">All upgrades</button>` : ''}
      ${cols.length > 1 ? `<button type="button" data-c="${n}" data-a="remove">Remove</button>` : ''}</div>
    </div>`;
  }
  const open = {};

  // value cell with the unmodified value next to it when they differ
  function changed(v, base, d, lowerBetter) {
    if (v == null) return '–';
    const s = num(v, d);
    if (base == null || num(base, d) === s) return s;
    const up = (v > base) !== !!lowerBetter;
    return `${s}<span class="was ${up ? 'up' : 'down'}">${v > base ? '▲' : '▼'} from ${num(base, d)}</span>`;
  }

  function render() {
    const focus = document.activeElement && document.activeElement.dataset && document.activeElement.dataset.c != null
      ? { ...document.activeElement.dataset, v: document.activeElement.type === 'checkbox' ? document.activeElement.value : null } : null;
    const scroll = [...document.querySelectorAll('#cmp .opts')].map(e => [e.parentNode.dataset.n, e.scrollTop]);
    const now = cols.map(c => C.compute(U(c), known(c))), base = cols.map(c => C.compute(U(c), raw(c)));
    const main = r => r.map(x => x.weapons[0] || null), w = main(now), w0 = main(base);
    const rows = [];
    const row = (label, html, vals, better) => {
      const ok = (vals || []).filter(v => v != null && isFinite(v));
      const top = better && ok.length > 1 && new Set(ok.map(v => v.toFixed(3))).size > 1 ? (better === 'high' ? Math.max(...ok) : Math.min(...ok)) : null;
      rows.push(`<tr><th scope="row">${label}</th>${html.map((h, i) => `<td${top != null && vals[i] === top ? ' class="best"' : ''}>${h}</td>`).join('')}${pad}</tr>`);
    };
    const pad = cols.length < MAX ? '<td></td>' : '';
    const group = t => rows.push(`<tr class="group"><th colspan="${cols.length + 1 + (pad ? 1 : 0)}" scope="colgroup">${t}</th></tr>`);
    const each = (a, b, f) => a.map((x, i) => f(x, b[i], i));
    const upCost = c => U(c).up.filter(x => c.ups.has(x.id)).reduce((s, x) => s + (x.cost || 0), 0);

    rows.push(`<tr><th scope="row">Units</th>${cols.map((c, i) => `<td>${controls(c, i, now[i])}</td>`).join('')}${cols.length < MAX ? '<td><button type="button" class="primary" data-a="add">Add unit</button></td>' : ''}</tr>`);

    group('Battalion');
    const cost = cols.map(c => U(c).cost == null ? null : U(c).cost + upCost(c));
    row('Cost', cols.map((c, i) => changed(cost[i], U(c).cost, 0, true)), cost, 'low');
    row('Build time', cols.map(c => U(c).time == null ? '–' : num(U(c).time) + ' s'), cols.map(c => U(c).time), 'low');
    row('Command points', cols.map(c => num(U(c).cp)), cols.map(c => U(c).cp), 'low');
    row('Soldiers', cols.map(c => num(U(c).size) + (U(c).m.length > 1 ? `<small>${U(c).m.map(b => b.c + ' × ' + esc(b.name || b.n)).join(', ')}; stats show the first</small>` : '')));
    const tot = each(now, base, (x, _, i) => x.hp * now[i].count);
    row('Total health', each(now, base, (x, b) => changed(x.hp * x.count, b.hp * b.count, 0)), tot, 'high');

    group('Per soldier');
    row('Health', each(now, base, (x, b) => changed(x.hp, b.hp, 0)), now.map(x => x.hp), 'high');
    row('Armor bonus', each(now, base, (x, b) => changed(Math.min(D.meta.cap, x.armorBonus), b.armorBonus, 0) + '%'), now.map(x => Math.min(D.meta.cap, x.armorBonus)), 'high');
    row('Speed', each(now, base, (x, b) => changed(x.speed, b.speed, 0)), now.map(x => x.speed), 'high');
    row('Vision', each(now, base, (x, b) => changed(x.vision, b.vision, 0)), now.map(x => x.vision), 'high');
    if (now.some(x => x.other.length || x.immune.size)) row('Other effects', now.map(x => [...x.other, ...(x.immune.size ? ['Immune to: ' + [...x.immune].slice(0, 6).map(dmgName).join(', ')] : [])].map(esc).join('<br>') || '–'));

    group('Main attack');
    const strike = (x, cls) => x ? C.hit(x, C.CLASSES[cls], '') : null;
    const inf = w.map(x => strike(x, 'infantry')), inf0 = w0.map(x => strike(x, 'infantry'));
    const dot = h => h && h.dot ? `<small>plus ${num(h.dot)} over time</small>` : '';
    row('Damage per hit, infantry', each(inf, inf0, (h, b, i) => h ? changed(h.direct, b && b.direct) + dot(h) +
      `<small>${esc(h.parts.filter(p => !p.dot).map(p => num(p.d) + ' ' + dmgName(p.t).toLowerCase() + (p.r ? ` (radius ${num(p.r)})` : '')).join(' + '))}</small>` : '<span class="none">No damaging attack found</span>'), inf.map(h => h && h.direct), 'high');
    row('Range', each(w, w0, (x, b) => x ? x.melee ? 'Melee' : changed(x.range, b && b.range, 0) : '–'), w.map(x => x && !x.melee ? x.range : null), 'high');
    row('≈ Time per attack', each(w, w0, (x, b) => x && x.cycle ? changed(x.cycle, b && b.cycle, 2, true) + ' s' : '–'), w.map(x => x && x.cycle || null), 'low');
    const dps = (xs, cls) => xs.map(x => x && x.cycle ? strike(x, cls).direct / x.cycle : null);
    const dN = dps(w, 'infantry'), dB = dps(w0, 'infantry');
    row('≈ Damage per second, infantry', each(dN, dB, (a, b) => changed(a, b, 1)), dN, 'high');
    const bN = dps(w, 'buildings'), bB = dps(w0, 'buildings');
    row('≈ Damage per second, buildings', each(bN, bB, (a, b) => changed(a, b, 1)), bN, 'high');
    row('≈ Whole battalion, infantry', each(dN, dB, (a, b, i) => changed(a == null ? null : a * now[i].count, b == null ? null : b * base[i].count, 0)), dN.map((a, i) => a == null ? null : a * now[i].count), 'high');

    group('Damage per hit by target, before armor');
    for (const cls of Object.keys(C.CLASSES)) {
      const a = w.map(x => strike(x, cls)), b = w0.map(x => strike(x, cls));
      row('Against ' + cls, each(a, b, (h, k) => h ? changed(h.direct, k && k.direct) : '–'), a.map(h => h && h.direct), 'high');
    }
    if (now.some(x => x.weapons.length > 1)) row('Other weapons', now.map(x => x.weapons.slice(1).map(y => {
      const h = C.hit(y, C.CLASSES.infantry, '');
      return `${num(h.direct)} damage, ${y.melee ? 'melee' : 'range ' + num(y.range, 0)}<small>${esc(y.name)}</small>`;
    }).join('') || '–'));

    if (cols.length > 1) {
      group('Head to head: main attack of the row against the unit in the column');
      cols.forEach((c, a) => {
        const v = now.map((def, b) => a === b || !w[a] ? null : C.versus(now[a], w[a], def));
        row(esc(U(c).name), v.map(x => !x ? '–' : !x.dmg ? 'No damage' :
          `${num(x.dmg)} per hit${x.dot ? `<small>plus ${num(x.dot)} over time</small>` : ''}<small>${num(x.hits)} ${x.hits === 1 ? 'hit' : 'hits'} to kill one${x.time ? `, ≈ ${num(x.time, 1)} s` : ''}</small>`));
      });
    }

    group('Damage taken by attack type, lower is better');
    const types = ['SLASH', 'PIERCE', 'SPECIALIST', 'CAVALRY', 'CRUSH', 'CHOP', 'URUK', 'HERO', 'HERO_RANGED', 'CAVALRY_RANGED', 'SIEGE', 'STRUCTURAL', 'FLAME', 'FROST', 'MAGIC', 'WATER'];
    for (const t of types) {
      const a = now.map(x => C.taken(x, t)), b = base.map(x => C.taken(x, t));
      row(dmgName(t), each(a, b, (x, y) => changed(x, y, 0, true).replace(/^([\d.,]+)/, '$1%')), a, 'low');
    }

    $('cmp').innerHTML = `<colgroup><col class="lab">${'<col class="unit">'.repeat(cols.length)}${pad ? '<col>' : ''}</colgroup><tbody>${rows.join('')}</tbody>`;
    $('cmp').style.minWidth = (innerWidth <= 720 ? 112 + 236 * cols.length + 110 : 190 + 300 * cols.length + (pad ? 130 : 0)) + 'px';
    scroll.forEach(([n, y]) => { const e = document.querySelector(`#cmp details[data-n="${n}"] .opts`); if (e) e.scrollTop = y; });
    if (focus) {
      const e = [...document.querySelectorAll(`#cmp [data-c="${focus.c}"]`)].find(x => x.dataset.k === focus.k && x.dataset.a === focus.a && (focus.v == null || x.value === focus.v));
      if (e) e.focus({ preventScroll: true });
    }
    save();
  }

  $('cmp').addEventListener('change', e => {
    const { c: n, k } = e.target.dataset, c = cols[n];
    if (!c) return;
    if (k === 'army') {
      const r = ARMY[e.target.value], cat = U(c).cat, ids = rosterOf(r);
      cols[n] = fresh(r.id, ids.find(id => D.units[id].cat === cat) || ids[0]);   // same role in the new army
      open[n] = false;
    } else if (k === 'unit') { cols[n] = fresh(c.army, e.target.value); open[n] = false; }
    else if (k === 'rank') {
      c.rank = +e.target.value;
      U(c).up.forEach(u => { if (u.lv && c.rank < Math.min(u.lv[1], 1 + u.lv[0])) c.ups.delete(u.id); });
    } else if (k === 'mode') c.mode = e.target.value;
    else if (k === 'up') c.ups[e.target.checked ? 'add' : 'delete'](e.target.value);
    else if (k === 'buff') c.buffs[e.target.checked ? 'add' : 'delete'](+e.target.value);
    render();
  });
  $('cmp').addEventListener('toggle', e => { if (e.target.dataset.n != null) open[e.target.dataset.n] = e.target.open; }, true);
  $('cmp').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    const n = +b.dataset.c, c = cols[n];
    if (b.dataset.a === 'add') cols.push(fresh(cols[cols.length - 1].army, cols[cols.length - 1].unit));
    if (b.dataset.a === 'remove') { cols.splice(n, 1); for (let i = n; i < MAX; i++) open[i] = open[i + 1]; }
    if (b.dataset.a === 'raw') cols[n] = Object.assign(fresh(c.army, c.unit), { mode: c.mode });
    if (b.dataset.a === 'full') U(c).up.forEach(u => c.ups.add(u.id));
    render();
  });

  // ---------------------------------------------------------------- all units
  const LIST = [];
  for (const a of D.armies) for (const id of rosterOf(a)) {
    const u = D.units[id], x = C.compute(u, { rank: 1, ups: new Set(), buffs: new Set(), mode: '', known: a.known });
    const w = x.weapons[0], h = w && C.hit(w, C.CLASSES.infantry, '');
    LIST.push({ a, u, name: u.name, army: a.name, cat: CAT_LABEL[u.cat] || u.cat, cost: u.cost, cp: u.cp, size: u.size, hp: x.hp, total: x.hp * x.count,
      dmg: h ? h.direct : null, bld: w ? C.hit(w, C.CLASSES.buildings, '').direct : null, dps: h && w.cycle ? h.direct / w.cycle : null, range: w && !w.melee ? w.range : null, speed: x.speed });
  }
  const HEAD = [['name', 'Unit'], ['army', 'Army'], ['cat', 'Type'], ['cost', 'Cost', 1], ['cp', 'Command points', 1], ['size', 'Soldiers', 1], ['hp', 'Health', 1],
    ['total', 'Total health', 1], ['dmg', 'Damage', 1], ['dps', '≈ Per second', 1], ['bld', 'Vs buildings', 1], ['range', 'Range', 1], ['speed', 'Speed', 1]];
  let sort = ['army', 1], shown = [];
  function list() {
    const q = $('q').value.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    const plain = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    shown = LIST.filter(r => (!q || plain(r.name).includes(q)) && (!$('fArmy').value || r.a.id === $('fArmy').value) && (!$('fCat').value || r.u.cat === $('fCat').value));
    const [k, dir] = sort;
    if (k !== 'army' || dir < 0) shown.sort((x, y) => x[k] == null ? 1 : y[k] == null ? -1 : (typeof x[k] === 'string' ? x[k].localeCompare(y[k]) : x[k] - y[k]) * dir);
    $('count').textContent = shown.length + (shown.length === 1 ? ' entry' : ' entries');
    $('list').innerHTML = '<thead><tr><th></th>' + HEAD.map(([id, t, n]) => `<th scope="col"${n ? ' class="n"' : ''}${id === k ? ` aria-sort="${dir > 0 ? 'ascending' : 'descending'}"` : ''}><button type="button" data-s="${id}">${t}${id === k ? (dir > 0 ? ' ▲' : ' ▼') : ''}</button></th>`).join('') +
      '</tr></thead><tbody>' + (shown.map((r, i) => `<tr><td><button type="button" data-i="${i}" aria-label="Compare ${esc(r.name)}">Compare</button></td>` + HEAD.map(([id, , n]) => `<td${n ? ' class="n"' : ''}>${n ? num(r[id]) : id === 'name' ? `<span class="who">${icon(r.u)}${esc(r.name)}</span>` : esc(r[id])}</td>`).join('') +
      '</tr>').join('') || `<tr><td colspan="${HEAD.length + 1}">No units match. Clear the search or pick another army.</td></tr>`) + '</tbody>';
  }
  $('list').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.s) {
      const numeric = HEAD.find(h => h[0] === b.dataset.s)[2];
      sort = sort[0] === b.dataset.s ? [sort[0], -sort[1]] : [b.dataset.s, numeric ? -1 : 1];
      list();
      document.querySelector(`#list [data-s="${sort[0]}"]`).focus();
    } else {
      const r = shown[b.dataset.i], c = fresh(r.a.id, r.u.id);
      if (cols.length < MAX) cols.push(c); else cols[MAX - 1] = c;
      render(); view('compare');
    }
  });

  // ---------------------------------------------------------------- frame
  function view(v) {
    document.querySelectorAll('nav button').forEach(b => b.setAttribute('aria-pressed', b.dataset.view === v));
    ['compare', 'browse', 'about'].forEach(id => { $(id).hidden = id !== v; });
    if (v === 'browse' && !$('list').innerHTML) list();
  }
  document.querySelector('nav').addEventListener('click', e => { if (e.target.dataset.view) view(e.target.dataset.view); });
  $('meta').textContent = `${Object.keys(D.units).length} units and heroes from ${D.armies.filter(a => !a.of).length} armies, read from the mod files of ${new Date(D.meta.files + 'T12:00').toLocaleDateString('en', { day: 'numeric', month: 'long', year: 'numeric' })}`;
  $('cap').textContent = D.meta.cap;
  $('fArmy').innerHTML = '<option value="">All armies</option>' + D.armies.map(a => `<option value="${a.id}">${esc(a.name)}</option>`).join('');
  $('fCat').innerHTML = '<option value="">All types</option>' + CATS.map(c => `<option value="${c}">${CAT_LABEL[c] || c}</option>`).join('');
  ['q', 'fArmy', 'fCat'].forEach(id => $(id).addEventListener('input', list));
  addEventListener('hashchange', () => { const l = load(); if (l.length) { cols = l; render(); } });

  cols = load();
  if (!cols.length) cols = [fresh('gondor', 'gondorarcherhorde'), fresh('rohan', 'rohanarcherhorde_mod')];
  render();
})();
