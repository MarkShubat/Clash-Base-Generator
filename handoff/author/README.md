# One Clan Capital attack, reproducible on your bridge

Golem Quarry, max district levels, **seed 300004**: this attack destroys the whole base in one attack.

- `board.json` – the base, already in `native_trial.simulate()` request format (items + obstacles);
- `attack.json` – 24 drops (card name, tile, tick = 50 ms), the seed and the result we get;
- `reproduce.py` – runs it: `python3 reproduce.py /path/to/clash-battle-engine` (exit code 0 = same result).

Result here: **3 stars, 100 %, 0 rejected drops.**

Notes:

- The attack is tuned to this base and is not 3 stars on every seed: on 32 other seeds (300000-300031)
  it gives 2.16 stars and 87.5 % on average, 5 of them 3 stars. Change `seed` in `attack.json` and
  `expected` to see other outcomes (seed 300000: 2 stars, 82 %).
- Engine commit `295253a`, game 19.32.4, Linux x86-64. Army levels are the maximum of each card.
- Two things differ from the plain bridge, both patched inside the script: drop points are fractional
  (the native command has 1/512 tile precision, `compile_orders` accepts whole tiles), and the seed is
  set through `timestamp` (the bridge always sends 1284).
- We have **not** compared this attack with the real game. Feedback on any mismatch is welcome.
