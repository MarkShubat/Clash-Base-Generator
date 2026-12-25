# Clash-Base-Generator

R17 — изолированный A/B на копии R15.3. Сборка из корня `python r17/build.py notebooks/R16.ipynb notebooks/R17.ipynb`. Запуск в Colab, 4096 пар на ветку. Данные в `training/R17_AB/`.

Из корня с Python 3.10+, GNU Make и зависимостями тестов R15 выполните `make release` для проверки и пересборки. Команда `make summary RUN=/path/to/R15_multi_v1` читает локальный снимок. [Подробности](REPO_MAP.md#сборка-и-тесты).


Генератор баз для Столицы клана (Clash of Clans). Бой считает оригинальный движок игры.

Начинать с [REPO_MAP.md](REPO_MAP.md) → [AGENTS.md](AGENTS.md) → [PROGRESS.md](PROGRESS.md) → [CHECKLIST.md](CHECKLIST.md) → [Plan.md](Plan.md).

## Обучение R15

[R15.ipynb](notebooks/R15.ipynb) · [Запуск и мониторинг](docs/R15.md) · [Награда](r15/rl/objective.py)

Первый запуск импортирует последний R13. Продолжение и отчёты находятся в `training/R15_multi_v1/`. При двух неудачах агент снова получает сигнал за звёзды и процент, который зависит от доли подтверждённых трёшек за последние 200 попыток на базах коллекции и восстанавливается при её падении. Контроль каждые 1024 эпизода. Пересборка — `python r15/rebuild.py`.

## Предыдущая версия R14

[Открыть R14.ipynb](notebooks/R14.ipynb) · [Запуск и мониторинг](docs/R14.md) · [Награда](r14/rl/objective.py)

R14 обучает PPO на индикаторе 3★ за две атаки. Сначала импортирует последний R13, дальше продолжает собственный checkpoint в `training/R14_multi_v1/`. Выполните обе ячейки в Colab. Стартовый контроль повторяется каждые 2048 эпизодов. Пересборка из корня — `python r14/rebuild.py`.

## Предыдущая версия R13

[Эксперимент R13](docs/R13.md) в Colab охватывает восемь районов без Столичного пика. Один эпизод включает до двух атак на район. Защита зафиксирована. Цель блока 6 — максимальная вероятность 3★. [Аудит награды](docs/R13.md#награда-и-блок-6) объясняет, где обучение отклоняется от этой цели.

- [R13.ipynb](notebooks/R13.ipynb) продолжает R13 или импортирует R12 при первом старте. Не запускайте второй процесс записи в тот же каталог Drive.
- [Тренер](r13/rl/train.py), [расписание и реплеи](r13/rl/raid13.py), [рельеф](r13/rl/terrain.py) и [адаптер движка](r13/rl/engine/capital.py) редактируются в `r13/`. Из корня выполните `python r13/rebuild.py` для обновления автономного ноутбука в Git. Drive автоматически не обновляется.
- В Google Drive откройте `Clash-Base-Generator/training/R13_multi_v1/`. Сводка находится в `live.json`, контроль и история в `metrics.json`, отчёт в `dashboard.html`.
- [Переход с R11 на R12](docs/R13.md#что-изменилось-в-r12), [R11](docs/R11.md), [ранние эксперименты](rl/README.md) и [поиск пар атак](docs/adaptive_pairs.md).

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
| `tests/` | `python3 -m pytest -q tests` |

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

### R15 · эксперимент производительности
[Два прогона по 30 минут](notebooks/R15_AB.ipynb) · [протокол и ограничения](docs/R15-perf.md).
Для второго сравнения CPU используйте [R15_Perf2](notebooks/R15_Perf2.ipynb) из той же сборки.

Для постоянного обучения на CPU запускайте [R15_Perf.ipynb](notebooks/R15_Perf.ipynb) вместо R15. Нужен существующий R15_multi_v1/latest.pt. Один писатель. Обе ячейки, 600 минут.

Для изолированной проверки числа проходов PPO см. [описание](docs/R15-perf.md) и [R15_PPO_probe.ipynb](notebooks/R15_PPO_probe.ipynb).

Для полного опыта A–D используйте [R15 Lab](notebooks/R15_Lab.ipynb) в отдельной CPU-среде. [Условия сравнения](docs/R15-perf.md).

### R15.3 и R16

- [R16.ipynb](notebooks/R16.ipynb) — изолированное сравнение B (R16) и A (R15.3).
- [R15_3.ipynb](notebooks/R15_3.ipynb) — продолжение основного обучения.
- [Сборщик](r15/release_pair.py) и [порядок запуска](docs/R15-perf.md#r153-и-r16).
