# Edain Unchained unit stats

A static page for comparing units of the Edain Unchained mod (Battle for Middle-earth II: Rise of the Witch-king) side by side: raw stats, upgrades, ranks, and buffs from heroes, spells and buildings.

Unofficial fan project. It contains names and numbers only: no game art, audio or code.

## View it

Open `docs/index.html` in a browser, or publish the `docs` folder with GitHub Pages (Settings > Pages > Deploy from a branch > `main`, `/docs`).

The address bar holds the current comparison, so a copied link reopens it.

## Update after a mod patch

Needs Python 3.10 or newer, no extra packages. Point it at the game folder that holds the mod's `.big` files; it only reads from there.

```
python tools/extract.py "C:/path/to/RotWK"
```

This rewrites `docs/data.js`. Optionally check the result with [Deno](https://deno.com):

```
deno run --allow-read tools/check.js
```

## Files

| File | Purpose |
| --- | --- |
| `tools/sage.py` | Reads `.big` archives and the game's `.ini` format |
| `tools/refpack.py` | Unpacks base layouts, to find which buildings each army has |
| `tools/extract.py` | Works out rosters, stats, upgrades and buffs, writes `docs/data.js` |
| `tools/check.js` | Checks the data and the calculator |
| `docs/calc.js` | Combines rank, upgrades and buffs into final numbers |
| `docs/app.js` | The page |

## Accuracy

The numbers come from the mod's files and have not been measured in the game. Attack timing, damage per second, the order of health bonuses and which of two non-stacking buffs wins are estimates. The page explains this under "How the numbers work".
