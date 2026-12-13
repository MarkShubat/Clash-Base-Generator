# PROGRESS

**Обновлено:** 2026-12-13  
**Целевая версия игры:** 19.32.4 (code 190032005)  
**SHA-256 APK:** `99b5441d2a85602801d3eedb14f37240641716f6e295c1c8a8dac5809d210bb0`

Статусы пунктов — только в `CHECKLIST.md`. Здесь — состояние, решения и следующий шаг.

## Текущий этап

Этап 2.0 (спайк Clan Capital): upstream автор добавил нативный Capital/Builder Base battle path в NathanNT/clash-battle-engine; наш fork MarkShubat/clash-battle-engine fast-forward обновлён до 6f169432dece3418b4b1c2862ca298cb229bd646 (2026-12-13). Локальный upstream acceptance suite `test_native_trial.py` успешно пройден: 9/9 тестов на runtime 19.32.4. `sim/test_capital_engine.sh` запускает suite через соседний checkout движка. Mountain Golem probe остаётся отдельной диагностикой.

Окружение 2.1 проверено: эталонный Home Village replay воспроизводится.

## Что подтверждено

- Проект использует согласованный комплект Clash of Clans 19.32.4 / build 190032005; APK и `lib/x86_64/libg.so` соответствуют требованиям upstream harness.
- Форк движка расположен рядом с проектом: `../clash-battle-engine`.
- Android API 34 x86-64 userland экспортирован: `../clash-battle-engine/.tools/game-runtime/android-api34-x86_64.tar`.
- Docker доступен пользователю `mark_shubat` без sudo (пользователь входит в группу `docker`).
- Виртуальное окружение проекта: `.venv`; запускать Python-команды из него.
- Успешный полный цикл на машине пользователя (2026-12-13):
  ```bash
  source .venv/bin/activate
  bash sim/export_userland.sh
  bash sim/verify.sh
  ```
- Фактический результат `sim/verify.sh`:
  `{"reference":{"stars":3,"destruction":100,"finalTick":1316},"repeatRuns":3,"noDeploymentStars":0,"noDeploymentDestruction":0}`
- Повторяемость проверена тремя запусками; no-deployment контроль вернул 0 звёзд и 0% разрушения.

## Что это доказывает — и чего не доказывает

- Подтверждена работоспособность Android/Bionic runtime setup и upstream native replay harness на целевой сборке 19.32.4.
- Подтверждён эталонный бой **Home Village**: 3 звезды, 100%, finalTick 1316.
- В upstream native_trial.py теперь присутствует отдельный Capital/Builder Base path: сборка district board, Capital roster и orders; replay_document.c загружает capital_district и district HP; resume_district() восстанавливает состояние района для следующей атаки.
- Upstream добавил test_native_trial.py с проверками 45 каталоговых раскладок, deployable cards, spell carry, damage resume и нескольких волн. Это подтверждает наличие реализации и тестового контракта в коде, но не прохождение тестов на нашей машине.
- Локальный Capital/Builder Base acceptance suite: `Ran 9 tests in 5.634s`, `OK`, exit code 0. Проверены 45-layout editor collection, deployable cards, spell/damage carry, board switching, combat powers, firing directions, invalid requests и split replay.
- Это подтверждает работу upstream Capital/Builder Base trial path на подготовленном локальном runtime 19.32.4. Это ещё не проверка нашего DH5 layout и не полноценная проверка `resume_district()` в двух последовательных атаках Raid Weekend.
- Успех Home Village replay и Capital acceptance suite подтверждают базовую среду и upstream bridge fixtures, но не завершение всей feasibility работы 2.0.

## Примеры районов от автора движка

- В `examples/capital/public-plans.json` сохранены все 30 Clan Capital layouts из публичной галереи upstream (снимок `tools/village-viewer/web/public-plans.json`, 2026-12-13).
- Для ближайшего теста есть `Golem Quarry 5 - 1` (`GolemQuarryDistrict`, DH5), источник: https://clancapitalbases.com/capital-hall-10/golem-quarry-level5/golemquarry5-base1/.
- Это восстановленные из публичных layout-источников примеры, а не реальные attack recordings. Перед тестом сверить состав и геометрию; преобразовать editor project в board contract `native_trial.simulate()`.

## Что есть в проекте

- Топология и начальная зона высадки всех 9 районов, подтверждены пользователем; источник — дамп v18.200.9, `docs/topology_source.md`.
- Инструменты APK: `tools/00_check_apk.py`, `01_inventory.py`, `02_classify.py`.
- SVG renderer uses replaceable sprites under `assets/capital/buildings/` and `assets/capital/traps/`; the images are now embedded as data URIs so generated SVGs are self-contained. See `assets/capital/README.md`.
- Added placeholders for Rocket Artillery, Small Hut and the runtime-table name `Mega Tesla` (the clash-data record calls it Hidden Mega Tesla).
- External Clan Capital inventory source audited in `docs/clash_data_audit.md`; it provides per-District-Hall building/trap counts and level gates, but no placement coordinates.
- Аудит upstream: `docs/open_source_engine_audit.md`. Первоначальный вывод «Capital flow не обнаружен» относился к HEAD 383138d от 11 декабря и теперь исторический; обновление автора 6f16943 добавило Capital/Builder Base native flow.
- Контракт исследования: `docs/battle_contract.md`; отдельно рассматриваются серверные данные, runtime-структуры и результаты движка.
- Старый APK 19.32.18 — только справочный. Не смешивать его бинарники/таблицы с комплектом 19.32.4.

## Принятые решения

- Не пишем собственный симулятор: используем оригинальный `libg.so` через headless harness.
- Базовый комплект — APK, `libg.so`, assets и таблицы одной сборки 19.32.4.
- Не переносим offsets, signatures, replay JSON и предположения Home Village на Clan Capital без проверки.
- Цель — несколько последовательных атак на один район до полного уничтожения; минимальная проверка механизма — две атаки.
- Сетевой перехват не обязателен. Не выдумываем Capital JSON/команды: используем upstream `native_trial.py` и адаптируем наш layout через явные проверки.
- Баланс берём из APK; таблицы декодируем адресно по мере выяснения боевого контракта.
- Топология хранится в исходных координатах; поворот выполняется только при SVG-рендеринге.
- Зона высадки = прямоугольники `DeployArea*` + `CAPITAL_BUILDING_NO_DEPLOY_MARGIN`, только поверх травы.
- Команды и скрипты должны давать короткий вывод; подробности сохраняются в `data/interim/`.
- С живой игрой взаимодействуем по минимуму, используем только её APK.
- Эталонные данные для проверки движка берём из `NathanNT/clash-battle-engine`.
- Для Capital queue/army/order contract используем upstream `native_trial.py` как подтверждённую отправную точку; собственную сериализацию сверяем с его registry и runtime tests.
- Обучение и тяжёлые прогоны запускает только пользователь. Облачный чат не видит файлы на его ПК: команды запускает он и присылает вывод.
- Патчи пользователя хранятся в `pathes/` (не попадает в git), применять через `git am pathes/<имя>.patch`.

## Следующий шаг

1. Убедиться, что локальный sibling checkout ../clash-battle-engine обновлён до 6f16943 (git pull --ff-only origin main).
1. Acceptance suite пройден (9/9); больше не требуется повторять базовую upstream fixture-проверку без изменений runtime/движка.
2. Собрать наш Golem Quarry DH5 layout в формате `native_trial.layout()` и проверить одну атаку.
3. Проверить две последовательные атаки на одном DH5 layout с переносом HP/уничтоженных зданий и ловушек через `resume_district()`.
4. После этого адаптировать генератор армии к подтверждённому registry/contract; не переносить старые гипотезы о Mountain Golem без сверки с registry.
5. Остальные независимые задачи: inventory DH5 vs pinned tables и `bash sim/check_env.sh`.

## Блокеры / неизвестное

- Наш DH5 layout ещё не прогнан через native Capital simulation.
- Нужна отдельная end-to-end проверка двух последовательных атак с `resume_district()` и Raid Weekend damage persistence semantics.

## Notes
- `district_topologies/turned_90/` — старые файлы, не используются.
