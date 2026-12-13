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
препятствий району проверяет наш `tools/layout.py`. Лимиты количества объектов не проверяет никто.

## Запуск

```bash
python3 tools/layout.py examples/golem_quarry/valid.board.json
bash sim/verify.sh               # один раз: подготовить runtime
bash sim/test_capital_engine.sh  # приёмочные тесты автора
bash sim/run_layout.sh                # только загрузка образца
bash sim/run_layout.sh --troops 20    # одна атака
bash sim/run_layout.sh МОЯ.json --troops 20
```

Полный ответ движка: `data/interim/run_layout.json`.

## Не проверено

- `run_layout.sh` ещё не запускался на настоящем `libg.so`.
- Перенос состояния между двумя атаками на нашей базе.
- Руины (`compounds`) в формат движка не входят.
