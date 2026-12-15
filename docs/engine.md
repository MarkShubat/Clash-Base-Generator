# Движок: как мы подаём базу и атаку

Свой симулятор не пишем. Бой считает `libg.so` 19.32.4 через мост
[NathanNT/clash-battle-engine](https://github.com/NathanNT/clash-battle-engine) (рядом: `../clash-battle-engine`).
Проверено против upstream `30999be`.

## Вход: `tools/village-viewer/native_trial.py::simulate()`

- `kind: "capital"`, `board.id` (например `GolemQuarryDistrict`);
- `board.items[]`: `key`, `x`, `y`, `level` (с 1), `mode` (по желанию);
- `board.obstacles[]`: `type`, `x`, `y`. Без них движок получает ровное поле без воды и скал;
- `army[]`: `type` (`capital:Super Barbarian`), `level`, `count`;
- `orders[]`: `type`, `x`, `y`, `at` (тики по 50 мс, по неубыванию);
- `from`, `until`: окно выдачи кадров, не длиннее 480 тиков, конец не позже 3599;
- `remaining[]` (HP по каждому item) и `carry[]` — перенос состояния на следующую атаку.

Координаты — клетки 0..49, те же, что в `district_topologies/`.

## Что движок НЕ проверяет

`layout()` смотрит только поле, наложения, уровень, mode и одну ратушу. Траву, зону высадки и соответствие
препятствий району, а также лимиты количества объектов проверяет наш `tools/layout.py`.

## Запуск

```bash
python3 tools/layout.py examples/golem_quarry/valid.board.json
bash sim/verify.sh               # один раз: подготовить runtime
bash sim/test_capital_engine.sh  # приёмочные тесты автора
bash sim/run_attack.sh           # все рецепты района на образцовой базе
bash sim/run_attack.sh scenarios/golem_quarry/single_golem.json --base МОЯ.json
```

Ответ движка: `data/interim/attacks/<рецепт>.json`. Отказы высадки (`rejected`) движок считает только для
команд внутри окна `from..until`, поэтому скрипт делает два вызова: начало боя и конец.

## Не проверено

- Совпадение боя с игрой; рецепты из `scenarios/` на `libg.so` ещё не запускались.
- Перенос состояния между двумя атаками на нашей базе (`sim/two_attacks.sh`, ещё не запускался).
- Руины (`compounds`) в формат движка не входят.
