# One Clan Capital attack, reproducible on your bridge

Golem Quarry, max district levels, seed 300000.

- `board.json` – the base, already in `native_trial.simulate()` request format (items + obstacles);
- `attack.json` – 24 drops (card name, tile, tick = 50 ms), seed and the result we get;
- `reproduce.py` – runs it: `python3 reproduce.py /path/to/clash-battle-engine` (exit code 0 = same result).

Result here: **2 stars, 82 %, 0 rejected drops, 4 attackers alive** (all Skeletons).

Notes:

- Engine commit `295253a`, game 19.32.4, Linux x86-64. Army levels are the maximum of each card.
- Two things differ from the plain bridge, both patched inside the script: drop points are fractional
  (the native command has 1/512 tile precision, `compile_orders` accepts whole tiles), and the seed is
  set through `timestamp` (the bridge always sends 1284).
- We have **not** compared this attack with the real game. Feedback on any mismatch is welcome.
