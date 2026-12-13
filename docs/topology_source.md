# Источник топологии

- Репозиторий: https://github.com/Enjoyop2/Clash-of-Clans-data-assets
- Коммит, на котором проверено: `26587c9757d9535ce568b651de28e1196ff90b94`
- Версия дампа: `v18.200.9`
- Версия APK проекта: не определена, сопоставление не делалось

## Используемые файлы
- `v18.200.9/logic/`: `capital_obstacles.csv`, `capital_ruins.csv`, `capital_buildings.csv`, `capital_districts.csv`, `globals.csv`
- `ALL_LEVELS/starting_<район> - <hash>.json` — конкретный файл каждого района записан в `source.level` его топологии

## Формат и координаты
- Поле 50×50, `cells[y][x]`, x вправо, y вниз; в SVG карта повёрнута на 90° по часовой.
- Уровень: `obstacles[]` (`data - 65000000` = номер записи в `capital_obstacles.csv`), `compounds[]` (`data - 62000000` = номер в `capital_ruins.csv`).
- Зона высадки: прямоугольники `DeployArea*`, расширенные на `CAPITAL_BUILDING_NO_DEPLOY_MARGIN`, только поверх травы.

## Запуск
```
python scripts/extract_topology.py <dump_dir> v18.200.9 "<dump_dir>/ALL_LEVELS/<файл уровня>" <район> district_topologies/<район>_topology.json
python scripts/generate_topology_svg.py
```

## Уровни объектов в экспериментах

Файлы `ALL_LEVELS/starting_<район>.json` используются как источник геометрии и расстановки, но их `lvl: 0` — базовый уровень объектов. В боевых сценариях и визуализациях экспериментальной ветки уровни повышаются отдельно по `capital_buildings.csv`, `capital_traps.csv` и `capital_characters.csv`, с ограничением максимальным уровнем района: Capital Peak 10; Barbarian Camp, Wizard Valley, Balloon Lagoon, Builder's Workshop, Dragon Cliffs и Golem Quarry 5; Skeleton Park и Goblin Mines 4. Для каждого объекта дополнительно соблюдается его собственный максимум из таблицы. Полный профиль и кодирование уровней описаны в `docs/capital_experiment.md`.
