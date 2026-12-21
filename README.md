# Clash-Base-Generator

Генератор баз для Столицы клана (Clash of Clans). Бой считает оригинальный движок игры.

Начинать с [PROGRESS.md](PROGRESS.md) → [CHECKLIST.md](CHECKLIST.md) → [Plan.md](Plan.md).

## Текущая версия

[Обучение R11](docs/R11.md) в Colab на восьми районах. Атакующий учится с подкреплением за две атаки. Защита развивается эволюционно, на время R11 её обновление отключено.

- Запуск — [R11.ipynb](notebooks/R11.ipynb). Для продолжения нужны Google Drive, среда движка и контрольная точка R10 или R11.
- Исходник тренера — [experiments/r11/train.py](experiments/r11/train.py). Проверка синхронизации с автономной сборкой — `python tests/test_r11.py`.
- [Дашборд](dashboard.py) и [план аналитики](docs/rl-analytics-dashboard.md).
- [Ранние эксперименты RL](rl/README.md) и [поиск пар атак](docs/adaptive_pairs.md) сохранены для регрессии и сравнения. Код двух атак по-прежнему использует части старого симулятора.

## Отдельная сборка редактора

Из корня репозитория выполните команды ниже. Папка назначения должна быть новой. Готовую папку можно перенести на другой компьютер с любым статическим HTTP-сервером.

```bash
python tools/build_editor.py dist/editor
python -m http.server 8000 --bind 127.0.0.1 --directory dist/editor
```

Откройте [редактор](http://127.0.0.1:8000/). [Форматы и ограничения](docs/layout_editor.md).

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
