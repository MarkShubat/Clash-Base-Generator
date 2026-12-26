# Карта репозитория

R19 — [запуск](r19/README.md), [сборка](r19/build.py), [Drive API](r19/storage.py), [OAuth](r19/authorize.py), [тесты](r19/test_storage.py), [ноутбук](notebooks/R19.ipynb). Тренер из R18 без изменений.
R18 — [сборщик из R17](r18/build.py), [правила волн](r18/waves.py), [тесты](r18/test_waves.py), [ноутбук](notebooks/R18.ipynb). Изолированная ветка experiment/r18-waves, результаты на Drive в training/R18_multi_v1. [Проверка запуска и продолжения](r18/test_notebook.py).

R17 — `r17/build.py` собирает эксперимент из R16, `r17/transfer.py` хранит проверенные демонстрации, `r17/test_transfer.py` проверяет отбор.

## С чего начать

1. В новом чате сначала прочитать эту карту. Проверить текущую ветку и последние коммиты. При локальной работе использовать `git status -sb`, `git fetch --all` и `git branch -avv`. Новые изменения могут оставаться в рабочей ветке.
2. Свериться с [AGENTS.md](AGENTS.md), началом [PROGRESS.md](PROGRESS.md) и нужным разделом [CHECKLIST.md](CHECKLIST.md). Различать готовность сборки, запуск в Colab и измеренный результат.
3. В [Plan.md](Plan.md) блок 6 задаёт главную цель — максимизировать вероятность 3★ за две атаки. Правила обучения и ограничения текущей реализации описаны в [docs/R15.md](docs/R15.md).

## R15

Актуальная версия кода тренирует атакующего на восьми районах без Столичного пика. Какой прогон сейчас активен, проверять по телеметрии.

| Задача | Файлы от корня репозитория |
|---|---|
| Запуск и сборка | [notebooks/R15.ipynb](notebooks/R15.ipynb), [r15/rebuild.py](r15/rebuild.py) |
| Цель PPO и сравнение неудач по последним 200 попыткам | [r15/rl/objective.py](r15/rl/objective.py) |
| Тренер, перенос состояния, контрольные прогоны | [r15/rl/train.py](r15/rl/train.py) |
| Расписание заданий и архив реплеев | [r15/rl/raid15.py](r15/rl/raid15.py) |
| Сводка и HTML-отчёт | [r15/rl/dashboard.py](r15/rl/dashboard.py), [r15/rl/dashboard15.html](r15/rl/dashboard15.html) |
| Наблюдение за боем, геометрия баз, адаптер движка | [r13/rl/reactive.py](r13/rl/reactive.py), [r13/rl/terrain.py](r13/rl/terrain.py), [r13/rl/engine/capital.py](r13/rl/engine/capital.py) |
| Тесты, обновляемые сборщиком | [r15/tests/rl/test_r15.py](r15/tests/rl/test_r15.py), [r15/tests/rl/test_schedule15.py](r15/tests/rl/test_schedule15.py), [r13/tests/rl/test_r12.py](r13/tests/rl/test_r12.py) |
| Разбор телеметрии | [.agents/skills/raid-telemetry/SKILL.md](.agents/skills/raid-telemetry/SKILL.md) |

## Сборка и тесты

- [Makefile](Makefile) и [обёртка](tools/r15_workflow.py) поддерживают VERSION=r15. `make test` собирает временную копию и запускает тесты пакета и сводки. `make build` только собирает. `make release` проверяет тесты и повторяемость до замены локального ноутбука. Нужен исходный ноутбук. [Порядок выпуска](.agents/skills/raid-release/SKILL.md).
- `make summary RUN=/path/to/R15_multi_v1` или `python tools/raid_summary.py RUN_DIR --window 200`. Нужны metrics.json и <район>/pairs.json. [Сводка](tools/raid_summary.py) показывает последние 200 и предыдущие до 200 доступных пар по району и режиму с начала R15 (human, policy, без default). История ограничена 1024 парами на район до фильтрации. Это отдельное окно от PPO.
- verified — подтверждённые трёшки, raw — все трёшки, avg — среднее разрушение. S/F/H1 — доля пар со Спарки, заморозкой и спешкой в первой волне соответственно (для первых двух учитываются обе волны). Пропуски помечены ?. Контроль и validation разбирать отдельно. [Решения](docs/DECISIONS.md).


- Править исходники из таблицы. Из корня выполнить `python r15/rebuild.py`. Сборщик обновляет 13 файлов в сжатом `PAYLOAD` и удаляет перечисленные в скрипте файлы R14. Остальные зависимости берёт из прежнего пакета. В частности, корневой `rl/engine/capital.py` отличается от используемого в R15 адаптера.
- Пересборка меняет локальный ноутбук. Копия на Google Drive обновляется отдельно. Для запуска Colab нужны среда движка, базы и сохранение на Диске.
- Общие тесты из корня — `python -m pytest -q tests`. Для регрессии R15 Colab запускает `unittest discover` из распакованного пакета, где `rl/` содержит модули нужной версии. Для отдельного запуска из корня распакованного проекта использовать `PYTHONPATH=. python -m unittest discover -s tests/rl` с установленными зависимостями и доступным движком для интеграционных проверок.

## Данные за пределами Git

Все пути ниже указаны относительно `Clash-Base-Generator/` на Google Drive.

- `hall_of_fame/<район>/` — обучающая коллекция. Подкаталог `validation/` содержит отложенные базы.
- `training/R15_multi_v1/latest.pt` — продолжение R15. При первом запуске используется `training/R13_multi_v1/latest.pt`. R14 пропускается. Веса и данные прогона в Git не добавлять.
- В `training/R15_multi_v1/` смотреть `status.json`, `live.json`, `metrics.json`, `dashboard.html` и `<район>/pairs.json`. Счётчик R15 равен `episodes − r15Origin`. Поле `reward` показывает факт 3★ по движку, `ppoTarget` — цель обучения. Для проверки веса использовать `windowN`, `windowWins` и `failureWeight`.

## Остальные разделы

| Путь | Назначение |
|---|---|
| `r13/`, `r14/`, `experiments/r11/`, `rl/` | Предыдущие версии и эксперименты. Часть R13 используется в R15 |
| `sim/` | Окружение движка, атаки, эволюция и коэволюция |
| `tools/` | Работа с APK, топология, рендер, [проверка базы](tools/layout.py), [сборка редактора](tools/build_editor.py) |
| `district_topologies/`, `district_svgs/`, `data/processed/` | Топология и карты девяти районов, препятствия и лимиты объектов |
| `config/`, `scenarios/`, `examples/` | Настройки, рецепты атак и образцы баз |
| `web/layout-editor/`, `assets/` | Редактор и спрайты |
| `docs/`, `docs/archive/` | Документация и архив |

## Поддержка карты

При смене версии или структуры обновлять карту в том же коммите. Сверять пути с текущей веткой, а состав пакета — со сборщиком и ноутбуком.

## perf/r15
Опциональные ускорения — r15/rl/perf.py, интеграция в train.py и адаптер R13.
Сборщик включает ещё два файла (perf.py и test_perf.py, всего 13).
После make release выполнить python r15/ab.py для notebooks/R15_AB.ipynb.
См. docs/R15-perf.md и r15/bench_ppo.py.
- r15/ab.py также создаёт notebooks/R15_Perf2.ipynb (Perf против NEXT).
- r15/permanent.py после make release создаёт notebooks/R15_Perf.ipynb для продолжения R15.

- Опыт PPO 3/2 на копиях — [генератор](r15/ab.py), [настройки](r15/rl/perf.py), [ноутбук](notebooks/R15_PPO_probe.ipynb), [инструкция](docs/R15-perf.md).

- [R15 Lab](notebooks/R15_Lab.ipynb) — сборка через [ab.py](r15/ab.py), процессы, GAE, выбор баз и память в [lab.py](r15/rl/lab.py), интеграция в [train.py](r15/rl/train.py). [Порядок проверки](docs/R15-perf.md).

### R15.3 и R16

- [R16.ipynb](notebooks/R16.ipynb) — изолированное сравнение B (R16) и A (R15.3).
- [R15_3.ipynb](notebooks/R15_3.ipynb) — продолжение основного обучения.
- [Сборщик](r15/release_pair.py) и [порядок запуска](docs/R15-perf.md#r153-и-r16).

### Защитник

- [Проект, импорт фреймов E2, пилот и лимиты](docs/DEFENDER.md). Реализация по CHECKLIST.md.
