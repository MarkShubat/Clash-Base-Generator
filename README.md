# Clash-Base-Generator

Генератор баз для Столицы клана (Clash of Clans). Бой считает оригинальный движок игры.

Начинать с [PROGRESS.md](PROGRESS.md) → [CHECKLIST.md](CHECKLIST.md) → [Plan.md](Plan.md).

Текущий приоритет: довести одноступенчатую атаку на Golem Quarry до 0 отклонённых высадок, проверить её на независимых seed и сохранить эталонные сценарий/replay. Затем отдельно исследовать последовательность двух атак и подготовить коэволюцию базы и атак. Подробности — в [PROGRESS.md](PROGRESS.md) и [Plan.md](Plan.md).

## Где что лежит

| Путь | Что внутри |
|---|---|
| `district_topologies/`, `district_svgs/` | рельеф и зоны высадки 9 районов, карты |
| `data/processed/` | препятствия районов и лимиты объектов |
| `examples/` | образцы баз |
| `scenarios/` | рецепты атак |
| `handoff/` | пакеты для автора движка |
| `tools/` | APK, топология, рендер, проверка базы (`layout.py`) |
| `sim/` | окружение движка и запуск атак |
| `web/layout-editor/`, `assets/` | редактор баз и спрайты |
| `docs/` | актуальные заметки; `docs/archive/` — старое |
| `tests/` | `python3 -m pytest -q` |

## Частые команды

```bash
python3 tools/layout.py examples/golem_quarry/valid.board.json   # проверить базу
bash sim/run_attack.sh                                          # атаки по рецептам
python -m http.server 8000      # редактор: http://localhost:8000/web/layout-editor/
python tools/generate_topology_svg.py                            # перерисовать карты
```

Подробнее: [движок](docs/engine.md), [редактор](docs/layout_editor.md), [топология](docs/topology_source.md).
SVG и редактор показывают карту повёрнутой на 90° по часовой; координаты в JSON не поворачиваются.

## Зона высадки

Прямоугольники `DeployArea*` из `capital_districts.csv`, расширенные на `CAPITAL_BUILDING_NO_DEPLOY_MARGIN`,
только поверх травы.
