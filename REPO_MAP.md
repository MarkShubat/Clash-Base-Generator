[G2.1 · независимые заполнения и библиотека](docs/G21.md)
[G2.0 · стены и потенциал фрейма](docs/G2-frame.md)
[G1.2 · генерация](docs/G12-run.md) · [код](g0/g12.py)
[G1.1 · глубина и прикрытие](docs/G11.md) · [поиск](g0/g11.py)
[G1.2 · фриз и ловушки](docs/G12.md)
[Дистанции](docs/Spacing.md) · [расчёт](g0/key_spacing.py)

[G1 · пилот генерации](docs/G1.md) · [поиск](g0/pilot_g1.py) · [проверка](g0/verify_g1.py)

[G0 · B4](docs/G0-B4.md) · [расчёт](g0/check_b4.py)

[G0 · B3.6](docs/G0-B36.md) · [поиск](g0/check_b36.py) · [проверка](g0/report_b36.py)

[G0 · B3.5, планы B3.6 и B4](docs/G0-B35.md) · [расчёт](g0/check_b35.py)

[G0 · B3.4](docs/G0-B34.md) · [расчёт](g0/check_b34.py)

[G0 · B3.3 и следующая проверка](docs/G0-B33.md) · [расчёт](g0/check_b33.py)

[G0 · результаты B3.2 и план B3.3](docs/G0-B32.md) · [проверка](g0/check_b32.py)

[G0 · протокол B3.2 и результаты B3.1](docs/G0-expert.md) · [чтение ответов](g0/answers_b3.py) · [признаки](docs/G0-A6.csv)

[G0-A1 · карты прикрытия](docs/G0-A1.md) · [код](g0/coverage_a1.py) · [проверки](g0/check_a1.py)

[G0 · план и результаты](docs/G0.md) · [66 баз](docs/G0-pilot.md) · [скрипт пилота](g0/pilot.py)

[Аудит R27.6](docs/R27-audit.md) · [отчёт](r27/audit27.py) · [чтение](r27/state27.py) · [проверка](r27/check_audit27.py)

[R27.6 · сборка Colab](r27/colab.py) · [шаблон](notebooks/R27_6.ipynb) · [управление подкреплениями](r27/support27.py) · [проверка](r27/check_colab.py)

[Итоги R27](docs/R27-pilot.md) · R26 HOF остаётся рабочей версией.

[R27 · эксперимент](r27/README.md) · [сборка](r27/build.py) · [сиды](r27/seeds27.py) · [приём записей](r27/demos27.py) · [ветки эксперимента](r27/experiment.py) · [A–F](r27/probe27.py) · [разбор исполнения](r27/execution_report.py) · [подражание](r27/imitate27.py) · [сравнение](r27/compare.py) · [выбор армий](r27/army27.py) · [сбор записей](r27/inbox.py)

# Карта проекта

[План R27](docs/R27.md) · аудит 159456 и порядок внедрения.

[R26](r26/README.md) · [сборка](r26/build.py) из r25.1.1.zip · [изменения](r26/release.patch) · [время и реакция](r26/timing.py) · [панель](r26/panel26.py) · [миграция и транспорт](r26/check.py) · [тесты](r26/test_r26.py) · [нативная проверка](r26/late_check.py) · [сборка Colab](r26/book.py) · [шаблон](notebooks/R26.ipynb).

R25.1.1 · python r25/lease_fix.py r25.1.zip и python r25/test_lease_fix.py r25.1.zip. Общий lease с R25.1.

[Перенос Тесл](r25/tesla.h) · [нативный контроль](r25/tesla_check.py).

[Отдельный выпуск R25.1, раскрытие Теслы](r25/patch.py) · [тесты](r25/test_tesla.py). На Drive R25_1.ipynb и r25.1.zip используют сохранение R25. План работы с hall_of_fame см. в CHECKLIST.md.
[R25](r25/README.md) · [маска](r25/zone.py) · [сборка](r25/build.py) · [книга](r25/book.py) · [шаблон](notebooks/R25.ipynb) · [проверка восстановления](r25/check.py) · [регрессии](r25/test_zone25.py) · [нативные пробы](r25/audit.py). Источник сборки на Drive в runtime/releases/r24.1.zip.

R24.ipynb использует исправленный r24.1.zip из [сборщика R24](r24/build.py).

[R24](r24/README.md) · [сборщик](r24/build.py) · [ячейки](r24/book.py) · [проверки](r24/check.py) · [Colab](notebooks/R24.ipynb).

Сначала [правила](AGENTS.md), [состояние](PROGRESS.md) и [открытые задачи](CHECKLIST.md). Сверить ветку с GitHub. Загрузка ноутбука на Drive выполняется отдельно от Git.

| Задача | Где смотреть |
|---|---|
| R23.1 · Drive | [Сборка](r231/build.py), [изменения R23](r231/release.patch), [нативная проверка выживших](r231/return_check.py), [результаты](docs/architecture/R23_zone.md) |
| R23 · Drive | [Аудит зоны и Jump](docs/architecture/R23_zone.md), [сборка](r23/build.py), [релиз](r23/release.py), [патч](r23/zone.patch), [проверка](r23/native_jump.py), [рельеф](r23/native_terrain.py), [пробы](r23/audit.py), [тесты R22](r23/test_zone.py) |
| R22 | [Запуск](r22/README.md), [награда и расписание](r22/raid22.py), [интеграция тренера и Drive](r22/release.patch), [сборка](r22/build.py), [проверки](r22/test_r22.py), [книга](notebooks/R22.ipynb) |
| Кандидат lease5 (не развёрнут) | [5 минут, тесты и сборка](r21/lease5/README.md) |
| R21.4.1, гоблиномёты и позиции | [Запуск](docs/architecture/R21_4.md), [сборка](r21/guards214/build.py), [адаптер](r21/guards214/guards.py), [локальная таблица](r21/guards214/raid_assets.py), [мост](r21/guards214/guards.h), [проверки](r21/guards214/guard_check.py), [книга](notebooks/R21_4_1.ipynb) |
| R21.3, перенос гарнизонов | [Инструкция](docs/architecture/R21_3.md), [сборка](r21/guards/build.py), [состояние](r21/guards/guards.py), [мост](r21/guards/guards.h), [тесты](r21/guards/guard_check.py), [ноутбук](notebooks/R21_3.ipynb) |
| R21, обучение и запуск | [инструкция](docs/architecture/R21.md), [таблица](r21/config.py), [проверка настроек](r21/focus.py), [задания R21.2](r21/cliffs.py), [сборка](r21/build.py), [изменения к R20.2](r21/trainer.patch), [проверки](r21/test_clear.py), [транспорт](r21/test_runtime.py), [ноутбук](notebooks/R21.ipynb) |
| R20, запуск и откат | [инструкция](docs/architecture/R20.md), [настройки](notebooks/R20.ipynb), [манифест](r20/release.json) |
| R20, выпуск | [сборщик](r20/build.py), [загрузчик](r20/bootstrap.py), [хранилище](r20/runtime.py), [тесты](r20/test_runtime.py) |
| R19, доступ и откат | [OAuth](r19/README.md), r19/authorize.py, r19/storage.py, r19/build.py |
| Зафиксированный тренер | R19 наследует R18. Сборка R20 машинно извлекает его 57 файлов из R19. Для разбора распаковать ZIP в отдельный каталог и читать trainer/rl/ |
| Изменения тренера | r18/waves.py и r18/build.py, r17/transfer.py и r17/build.py. Базовые PPO и награда в r15/rl/train.py и objective.py, адаптер и геометрия в r13/rl/ |
| Телеметрия | status.json, perf.json, live.json, metrics.json, район/pairs.json. [Методика](.agents/skills/raid-telemetry/SKILL.md) |
| Движок и карты | sim/, tools/layout.py, district_topologies/, district_svgs/, data/processed/, scenarios/, [движок](docs/engine.md) |
| Защита | [план и критерии](docs/DEFENDER.md), [решения](docs/DECISIONS.md), [районы](docs/district-roadmap.md) |
| Отдельные исследования | [S0](docs/skeleton-s0.md), [план](Plan.md), tests/, handoff/author/ |
| Старые выпуски | [R15](docs/R15.md), [производительность](docs/R15-perf.md), docs/archive/. Makefile обслуживает только R15 |

На Drive в Clash-Base-Generator лежат notebooks/, runtime/, training/ и hall_of_fame/район/ с отдельным validation/. Сохранить R12 для первоначального импорта R13. Редактор развивается в отдельном Clash-Base-Editor.

[Коллекция hof_v001 и демонстрации E7.2-human](docs/DECISIONS.md) · [порядок внедрения](CHECKLIST.md).

[Приём коллекции](r26/collection26.py) и [проверки](r26/test_collection26.py) · включено в R26 HOF. PYTHONPATH=trainer:trainer/tools python r26/collection26.py hof_v001 training/R26_multi_v1/metrics.json из окружения распакованного R26.

[Сборка HOF](r26/hof_build.py) · PYTHONPATH=trainer:trainer/tools python r26/hof_build.py r26.zip hof_v001 metrics.json r26_hof.zip. [Блокнот](r26/hof_book.py) · python r26/hof_book.py R26.ipynb r26_hof.zip DRIVE_ID R26_HOF.ipynb. Данные только в приватном архиве Drive.
