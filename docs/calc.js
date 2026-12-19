/* Turns the extracted game data plus a chosen state (rank, upgrades, buffs) into numbers.
 *
 * Rules, as documented in the mod's own attributemodifier.ini:
 *   damage = (base + every DAMAGE_ADD) x every DAMAGE_MULT
 *   taken  = damage x armor coefficient x (1 - sum of ARMOR bonuses, at most 75 %)
 *   the same modifier never applies twice
 * Estimates: how "replace in category" buffs resolve, health order of operations, attack timing.
 */
(function (root) {
  'use strict';
  const D = root.DATA;

  // Stand-ins for "a typical target of this class" when a weapon has class-specific scalars.
  const CLASSES = {
    infantry: ['INFANTRY'], cavalry: ['CAVALRY'], heroes: ['HERO', 'INFANTRY'],
    monsters: ['MONSTER'], buildings: ['STRUCTURE']
  };

  function passes(fid, kinds, name) {
    const [mode, inc, exc] = D.filters[fid];
    const has = t => kinds.includes(t) || t === name;
    if (exc.some(has)) return false;
    if (mode === 'ALL') return true;
    return inc.length || mode === 'NONE' ? inc.some(has) : true;
  }

  function fires(m, active) {
    if ((m.x || []).some(u => active.has(u))) return false;
    if (!m.t.length) return true;
    return m.all ? m.t.every(u => active.has(u)) : m.t.some(u => active.has(u));
  }

  // The set that shares most conditions with the active flags and asks for nothing else.
  function pick(sets, flags) {
    let best = null, score = -1;
    for (const s of sets) {
      if (s[0].every(c => flags.has(c)) && s[0].length > score) { best = s; score = s[0].length; }
    }
    return best || sets.find(s => !s[0].length) || sets[0] || null;
  }

  function strength(mod) {
    return mod.m.reduce((n, [t, v]) =>
      n + (t === 'ARMOR' ? v : t === 'DAMAGE_MULT' || t === 'HEALTH_MULT' ? v - 100 : t === 'SPEED' ? (v - 100) / 2 : 1), 0);
  }

  function effectiveRank(unit, state) {
    let rank = state.rank || 1;
    for (const u of unit.up) {
      if (u.lv && state.ups.has(u.id)) rank = Math.max(rank, Math.min(u.lv[1], 1 + u.lv[0]));
    }
    return rank;
  }

  /** state: {rank, ups:Set, buffs:Set(index), mode:string, known:[upgrade]} */
  function compute(unit, state, bodyIndex) {
    const b = unit.m[bodyIndex || 0];
    const rank = effectiveRank(unit, state);
    const active = new Set([...(state.known || []), ...b.g, ...state.ups]);
    const mods = new Map();               // key -> where it comes from
    for (const l of unit.lv) if (l.r <= rank) { l.u.forEach(u => active.add(u)); l.m.forEach(m => mods.set(m, 'rank')); }
    for (const i of state.buffs) D.buffs[i].up.forEach(u => active.add(u));
    for (const m of b.am) if (fires(m, active)) mods.set(m.m, 'upgrade');
    for (const i of state.buffs) { const m = D.buffs[i].mod; if (m && !mods.has(m)) mods.set(m, i); }

    // Of the buffs flagged "replace in category" only one per category stays active.
    const strongest = {}, dropped = new Set();
    for (const k of mods.keys()) {
      const m = D.mods[k];
      if (!m.rep || !m.c) continue;
      const cur = strongest[m.c];
      if (!cur) strongest[m.c] = k;
      else if (strength(m) > strength(D.mods[cur])) { dropped.add(cur); strongest[m.c] = k; }
      else dropped.add(k);
    }

    const s = { hpAdd: 0, hpMul: 1, speed: 1, range: 0, vision: 0, rof: 1, heal: 0, armor: 0, armorBy: {}, add: [], mul: [], spell: 1, hasSpell: false, immune: new Set(), other: [] };
    for (const k of mods.keys()) {
      if (dropped.has(k)) continue;
      for (const [t, v, pct, types] of D.mods[k].m) {
        if (t === 'HEALTH') s.hpAdd += v;
        else if (t === 'HEALTH_MULT') s.hpMul *= v / 100;
        else if (t === 'SPEED') s.speed *= v / 100;
        else if (t === 'RANGE') s.range += v;
        else if (t === 'VISION') s.vision += v;
        else if (t === 'RATE_OF_FIRE') s.rof *= v / 100;
        else if (t === 'AUTO_HEAL') s.heal += v;
        else if (t === 'ARMOR') { if (types.length) types.forEach(x => { s.armorBy[x] = (s.armorBy[x] || 0) + v; }); else s.armor += v; }
        else if (t === 'DAMAGE_ADD') s.add.push([v, pct, types]);
        else if (t === 'DAMAGE_MULT') s.mul.push([v / 100, types]);
        else if (t === 'SPELL_DAMAGE') { s.spell *= v / 100; s.hasSpell = true; }
        else if (t === 'INVULNERABLE') types.forEach(x => s.immune.add(x));
        else if (t === 'RESIST_FEAR' && v > 0) s.other.push('Fear resistance ' + v + '%');
        else if (t === 'RESIST_TERROR' && v > 0) s.other.push('Terror resistance ' + v + '%');
        else if (t === 'RESIST_KNOCKBACK' && v > 0) s.other.push('Knockback resistance ' + v + '%');
        else if (t === 'EXPERIENCE' && v !== 100) s.other.push('Experience gain ' + v + '%');
        else if (t === 'RECHARGE_TIME' && v !== 100) s.other.push('Ability cooldown ' + v + '%');
      }
    }

    const aFlags = new Set(), wFlags = new Set(state.mode ? state.mode.split(' ') : []);
    b.au.forEach(m => { if (fires(m, active)) aFlags.add(m.f); });
    b.wu.forEach(m => { if (fires(m, active)) wFlags.add(m.f); });
    const aset = pick(b.as, aFlags), wset = pick(b.ws, wFlags);

    const weapons = (wset ? wset[1] : []).map(([slot, id]) => {
      const w = D.weapons[id];
      let live = w.dmg.filter(n => (n.q || []).every(u => active.has(u)) && !(n.x || []).some(u => active.has(u)));
      // Weapons that deal at most 1 damage only trigger animations, charges or summons.
      if (Object.values(CLASSES).every(c => { const h = hit({ dmg: live }, c, ''); return h.direct + h.dot <= 1; })) live = [];
      const dmg = live.map(n => {
          let d = n.d;
          if (!n.noadd) for (const [v, pct, types] of s.add) if (!types.length || types.includes(n.t)) d += pct ? n.d * v / 100 : v;
          if (n.t === 'MAGIC' && s.hasSpell) d *= s.spell;
          else for (const [v, types] of s.mul) if (!types.length || types.includes(n.t)) d *= v;
          return Object.assign({}, n, { d });
        });
      return { slot, id, name: w.n, range: w.range * (1 + s.range / 100), min: w.min, melee: w.melee, cycle: cycle(w) / s.rof, dmg };
    }).filter(w => w.dmg.length);
    weapons.sort((x, y) => (x.cycle > 60) - (y.cycle > 60));   // charges with a long cooldown are not the main attack

    return {
      name: b.name, count: b.c, rank,
      hp: (b.hp + s.hpAdd) * s.hpMul,
      speed: b.speed == null ? null : b.speed * s.speed,
      vision: unit.vision == null ? null : unit.vision * (1 + s.vision / 100),
      heal: s.heal, armorBonus: s.armor, armorBy: s.armorBy, armorId: aset && aset[1], immune: s.immune,
      weapons, other: [...new Set(s.other)], dropped, mods: [...mods.keys()].filter(k => !dropped.has(k)),
      kinds: b.k, obj: b.n.toUpperCase()
    };
  }

  /** Average seconds per shot, or 0 if the files give no timing. */
  function cycle(w) {
    const avg = a => (a[0] + a[1]) / 2;
    const pre = w.pt === 'PER_SHOT' ? w.pre : 0;
    if (w.clip > 0 && avg(w.reload) > 0) {
      const clipPre = w.pt === 'PER_CLIP' ? w.pre : 0;
      return ((pre + w.fire) * w.clip + avg(w.delay) * (w.clip - 1) + clipPre + avg(w.reload)) / w.clip / 1000;
    }
    const ms = pre + w.fire + avg(w.delay);
    return ms < 50 ? 0 : ms / 1000;       // one-off explosions have no meaningful rate
  }

  /** Damage of one hit before armor, for a target class or a computed unit. */
  function hit(weapon, kinds, name) {
    let direct = 0, dot = 0; const parts = [];
    for (const n of weapon.dmg) {
      if (n.f != null && !passes(n.f, kinds, name)) continue;
      let d = n.d;
      for (const [pct, f] of n.sc || []) if (passes(f, kinds, name)) d *= pct / 100;
      if (!d) continue;
      if (n.dot) { const [iv, dur] = n.dot; dot += d * Math.max(1, iv ? Math.floor(dur / iv) : 1); } else direct += d;
      parts.push({ d, t: n.t, r: n.r || 0, dot: n.dot });
    }
    return { direct, dot, parts };
  }

  /** Percentage of incoming damage of a type that gets through. */
  function taken(c, type) {
    if (c.immune.has(type)) return 0;
    const a = c.armorId ? D.armors[c.armorId] : {};
    const base = a[type] != null ? a[type] : a.DEFAULT != null ? a.DEFAULT : 100;
    const bonus = Math.min(D.meta.cap, c.armorBonus + (c.armorBy[type] || 0));
    return base * (1 - bonus / 100);
  }

  function versus(att, weapon, def) {
    const h = hit(weapon, def.kinds, def.obj);
    let dmg = 0, dot = 0;
    for (const p of h.parts) {
      const d = p.d * taken(def, p.t) / 100;
      if (p.dot) dot += d * Math.max(1, p.dot[0] ? Math.floor(p.dot[1] / p.dot[0]) : 1); else dmg += d;
    }
    const hits = dmg > 0 ? Math.ceil(def.hp / dmg - 1e-9) : Infinity;
    return { dmg, dot, hits, time: weapon.cycle ? hits * weapon.cycle : null };
  }

  root.Calc = { compute, hit, taken, versus, cycle, passes, pick, CLASSES, effectiveRank };
})(typeof window !== 'undefined' ? window : globalThis);
