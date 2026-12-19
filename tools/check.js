// Sanity checks for the generated data and the calculator:  deno run --allow-read tools/check.js
const here = new URL('../docs/', import.meta.url);
globalThis.window = globalThis;
for (const f of ['data.js', 'calc.js']) (0, eval)(Deno.readTextFileSync(new URL(f, here)));
const D = globalThis.DATA, C = globalThis.Calc;
let bad = 0, runs = 0;
const fail = (...a) => { bad++; if (bad < 40) console.log('FAIL', ...a); };
const near = (what, got, want) => { if (Math.abs(got - want) > 1e-6 * Math.max(1, Math.abs(want))) fail(what, 'got', got, 'want', want); };
const st = (army, o = {}) => ({ rank: 1, ups: new Set(), buffs: new Set(), mode: '', known: D.armies.find(a => a.id === army).known, ...o });

// 1. hand-calculated from the .ini files: 117 health, +88 heavy armor, ranks 110/109/109/115 %, 25 pierce +13 flame
for (const [army, id, fire, heavy] of [['gondor', 'gondorarcherhorde', 'upgrade_gondorfirearrows', 'upgrade_gondorheavyarmor'],
  ['rohan', 'rohanarcherhorde_mod', 'upgrade_rohanmodfirearrows', 'upgrade_rohanmodheavyarmor']]) {
  const u = D.units[id], inf = C.CLASSES.infantry, r5 = 1.1 * 1.09 * 1.09 * 1.15;
  let x = C.compute(u, st(army));
  near(id + ' raw health', x.hp, 117); near(id + ' raw damage', C.hit(x.weapons[0], inf, '').direct, 25);
  near(id + ' sword taken', C.taken(x, 'SLASH'), 150); near(id + ' cavalry taken', C.taken(x, 'CAVALRY'), 200);
  x = C.compute(u, st(army, { rank: 5, ups: new Set([fire, heavy]) }));
  near(id + ' full health', x.hp, 205 * r5); near(id + ' full damage', C.hit(x.weapons[0], inf, '').direct, 38 * r5);
  near(id + ' cavalry taken, heavy armor', C.taken(x, 'CAVALRY'), 133);
  if (x.armorId !== 'edainarcherheavyarmor') fail(id, 'armor set', x.armorId);
}
// Faramir level 6 (+25 % damage) and Horn of Gondor (+30 % damage) are different categories and multiply
{
  const u = D.units.gondorarcherhorde, find = f => u.b.find(i => f(D.buffs[i]));
  const a = find(b => b.src === 'Faramir' && b.lvl === 6), h = find(b => b.src === 'Horn of Gondor' && D.mods[b.mod].m.some(m => m[0] === 'DAMAGE_MULT'));
  const x = C.compute(u, st('gondor', { buffs: new Set([a, h]) }));
  near('Faramir + horn', C.hit(x.weapons[0], C.CLASSES.infantry, '').direct, 25 * 1.25 * 1.3);
}

// "0% ALL ALLIES" is a friendly-fire rule and must not touch enemies; trigger-only weapons must not be the main attack
{
  const main = (a, id) => C.compute(D.units[id], st(a)).weapons[0];
  near('Elrond damage', C.hit(main('imladris', 'imladriselrond'), C.CLASSES.infantry, '').direct, 250);
  if (main('harad', 'haradmumakil').id !== 'haradmumakilknockback') fail('mumakil main attack', main('harad', 'haradmumakil').id);
  if (main('gondor', 'gondorsiegeshield')) fail('siege shield should be unarmed');
}

// 2. every unit, every state of interest: finite, sane numbers
for (const a of D.armies) for (const id of [...a.units, ...(a.special || [])]) {
  const u = D.units[id], top = u.lv.length ? u.lv.at(-1).r : 1, all = new Set(u.up.map(x => x.id));
  const states = [st(a.id), st(a.id, { rank: top, ups: all }), ...u.b.map(i => st(a.id, { buffs: new Set([i]) })), st(a.id, { rank: top, ups: all, buffs: new Set(u.b) })];
  for (const s of states) for (let b = 0; b < u.m.length; b++) {
    runs++;
    const x = C.compute(u, s, b);
    if (!(x.hp > 0)) fail(id, 'health', x.hp);
    if (x.speed != null && !(x.speed >= 0)) fail(id, 'speed', x.speed);
    for (const w of x.weapons) {
      if (!(w.cycle >= 0) || !(w.range >= 0)) fail(id, w.id, 'cycle/range', w.cycle, w.range);
      for (const c of Object.values(C.CLASSES)) { const h = C.hit(w, c, ''); if (!(h.direct >= 0) || !(h.dot >= 0)) fail(id, w.id, 'damage', h.direct, h.dot); }
    }
    for (const t of ['SLASH', 'PIERCE', 'MAGIC', 'SIEGE']) { const v = C.taken(x, t); if (!(v >= 0 && v < 2000)) fail(id, 'taken', t, v); }
  }
  // buying everything must not make a unit weaker or frailer
  const lo = C.compute(u, st(a.id)), hi = C.compute(u, st(a.id, { rank: top, ups: all }));
  if (hi.hp < lo.hp - 1e-9) fail(id, 'loses health when fully upgraded', lo.hp, hi.hp);
  // The squire's weapon has no damage entry for Forged Blades in the mod's own files.
  if (lo.weapons[0] && !hi.weapons[0]) (id === 'amrothsquirespearmenhorde' ? console.log : fail)(id, 'loses its weapon when fully upgraded');
  else if (lo.weapons[0]) {
    const p = C.hit(lo.weapons[0], C.CLASSES.infantry, '').direct, q = C.hit(hi.weapons[0], C.CLASSES.infantry, '').direct;
    if (q < p - 1e-9) console.log('note', id, 'hits softer when fully upgraded', p, q);
  }
  for (const e of u.up) {   // an upgrade on sale should change something
    const x = C.compute(u, st(a.id, { ups: new Set([e.id]) }));
    const sig = y => JSON.stringify([y.hp, y.armorId, y.speed, y.armorBonus, y.armorBy, y.vision, y.weapons.map(w => [w.id, w.range, w.cycle, w.dmg])]);
    if (sig(x) === sig(lo)) console.log('note', id, 'upgrade without visible effect:', e.name);
  }
}
const ws = Object.values(D.units).map(u => ({ u, x: C.compute(u, st(D.armies.find(a => [...a.units, ...(a.special || [])].includes(u.id)).id)) }));
const timed = ws.filter(o => o.x.weapons[0] && o.x.weapons[0].cycle > 0);
console.log('slowest / fastest attacks', timed.sort((a, b) => b.x.weapons[0].cycle - a.x.weapons[0].cycle).slice(0, 4).concat(timed.slice(-4)).map(o => o.u.name + ' ' + o.x.weapons[0].cycle.toFixed(2)).join(', '));
console.log('armed', ws.filter(o => o.x.weapons[0]).length, 'of', ws.length, '| without timing', ws.filter(o => o.x.weapons[0] && !o.x.weapons[0].cycle).map(o => o.u.name).join(', '));
console.log(runs, 'states checked,', bad, 'failures');
if (bad) Deno.exit(1);
