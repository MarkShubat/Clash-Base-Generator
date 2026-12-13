# Аудит открытого боевого движка: NathanNT/clash-battle-engine

**Дата аудита:** 2026-12-12  
**Исследуемый проект:** https://github.com/NathanNT/clash-battle-engine  
**Проверенная ветка:** `main`, HEAD `383138dd136900241a911db94d4d93d47d128e85`  
**Первоначальная локальная сборка:** Clash of Clans 19.32.18, version code `190032019`.  
**Выбранная целевая сборка для интеграции движка:** upstream-tested Clash of Clans 19.32.4, version code `190032005`.

## Краткий вывод

Проект — сильный технический ориентир и потенциально большой ускоритель для запуска оригинального native combat engine. В нём уже реализованы загрузка Android x86-64 `libg.so` вне игрового клиента, регистрация локальных logic/CSV tables, сборка объектов боя, resident worker, C API и Python API для replay/live stepping и наблюдения состояния.

**Но готовой поддержки Clan Capital в проверенной версии репозитория не обнаружено.** Подтверждённая демонстрация и reference replay относятся к Home Village (TH7–19; показанный scripted attack — TH17). Упоминания `clan_capital` и `capital_object` находятся в общей схеме записи village/layout и не являются свидетельством реализации боевого режима.

Поэтому решение: **не начинать сейчас самостоятельную реализацию loader/runtime с нуля и не бросаться в широкое исследование Ghidra. Сначала использовать этот проект как reference harness и провести узкий порт/совместимость spike на нашей версии, параллельно выясняя Capital-specific battle contract.** Нативные оффсеты, сигнатуры, replay JSON и предположения о контексте не переносить без проверки.

## Что реально реализовано

Источник: `tools/clash-replay/README.md`, `standalone_replay.c`, `replay_document.c`, `clash_sim.h`, `clash_sim.py`, `prepare_game.py`.

1. **Resident Android x86-64 worker.** Процесс загружает оригинальную `libg.so` через `dlopen`, находит `JNI_OnLoad` через `dlsym`, получает базу модуля и проверяет несколько byte signatures.
2. **Native tables registry.** Код получает список table descriptors, читает локальные `logic/` и `csv/` файлы, вызывает native CSV parser, регистрирует таблицы, связывает ссылки и финализирует registry. Это важный готовый пример последовательности инициализации игровых таблиц.
3. **Сборка боя.** Адаптер разбирает replay document, создаёт village, загружает level/calendar/globals, создаёт defender/attacker avatars и commands, создаёт battle context, передаёт объекты в native replay loader.
4. **Симуляция и наблюдение.** Движок продвигается через native step function. API выдаёт tick, stars, destruction, завершение/финализацию, HP зданий, actor snapshots, а также опциональные projectile/spell/defense observations.
5. **Интерфейсы.** Есть C API, Python `ReplayPool`, пакетные прогоны, session/live stepping, deployment-команды и reset. Один worker держит один battle context за раз; таблицы остаются загруженными между сессиями.
6. **Проверка воспроизводимости.** `verify_reference.py` запускает один зафиксированный native replay трижды и сравнивает результат; также есть no-deployment контроль.

Это снимает значительную часть нашей первоначальной задачи по исследованию общей схемы загрузки и управления боем — по крайней мере для поддерживаемой автором сборки и режима.

## Что говорит о Clan Capital

Положительные, но ограниченные признаки:

- `analysis/schemas/village-layout.schema.json` допускает `village_type: clan_capital`.
- В той же схеме есть общий тип объекта `capital_object`.

Почему этого недостаточно:

- Поиск по текущей ветке по `clan_capital` находит только это поле схемы.
- Поиск по `district`, `raid weekend` и `capitalHall` не выявил реализаций Capital combat flow.
- Синтетическая схема village и примеры боёв ориентированы на Home Village; README описывает каталоги TH7–19 и Home Village attack strategies.
- Replay document требует `level`, `defender`, `attacker`, `calendar`, `globals`, `cmd`, `end_tick`, `timestamp`. Это контракт конкретного Home Village adapter, не установленный формат Clan Capital.
- В публичном API есть один активный battle session и reset исходной сессии из исходного документа. Механизм переноса повреждений/состояния района между отдельными Raid Weekend атаками не показан.

**Текущий статус Clan Capital: не подтверждён; не объявлять ни поддержанным, ни принципиально несовместимым.** Возможно, native context общий, но это предстоит доказать тестом на Capital-входе или исследованием соответствующего пути.

## Критическая несовместимость версий

| Параметр | Внешний проект | Наш APK |
|---|---:|---:|
| Версия | 19.32.4 | 19.32.18 |
| Version code | 190032005 | 190032019 |
| ABI выбранного worker | Android x86-64 | x86_64 присутствует; ARM64 также присутствует |
| Combat offsets/signatures | жёстко заданы под 19.32.4 | не проверены |

В `standalone_replay.c` явно задан `COC_CLIENT_BUILD 190032005`, а `replay_document.c` содержит layout constants только для build codes `190032005` и `180600006`; неизвестная сборка приводит к compile-time error. `matches_engine()` проверяет байтовые сигнатуры по фиксированным адресам. `prepare_game.py` дополнительно проверяет точный SHA-256 APK и content fingerprint 19.32.4. Поэтому подстановка нашего APK в штатный setup должна быть отклонена, а перенос адресов «как есть» небезопасен.

## Что можно переиспользовать

**Архитектурно (высокая ценность):**
- модель resident worker и отделение долгоживущего registry от battle context;
- общий порядок подготовки таблиц и их регистрации;
- разделение parse / prepare / load / step / observe / dispose;
- C ABI между native bridge и Python;
- проверку результата на эталонном replay и no-op control;
- подход к сбору snapshots и таймингов.

**Только после адаптации и проверки:**
- native offsets, function pointers, object sizes и byte signatures;
- список обязательных table slots и их финализация;
- структура replay document и command IDs;
- модель attacker/defender avatars и deployment;
- score/destruction extraction и state snapshots.

**Не считать готовым для нас:**
- Clan Capital/District combat;
- начальную зону высадки столицы и ограничения размещения;
- правила юнитов/заклинаний/защит районов;
- сохранение повреждений и persistent state между атаками;
- Raid Weekend sequence и итоговые правила разрушения района.

## Рекомендуемый план проверки

### A. Сначала проверить доступность и воспроизводимость внешнего harness
1. Получить исходники и зафиксировать лицензию MIT/атрибуцию при возможном заимствовании.
2. Подготовить именно авторский reference runtime 19.32.4 и выполнить его штатный reference test, если необходимые локальные APK/assets доступны.
3. Не коммитить APK, `libg.so`, Android system libraries и приватные runtime bundles.

### B. Узкий порт на 19.32.18
1. Сравнить 19.32.4 и 19.32.18 по APK identity, native dependencies, assets/tables и целевым функциям.
2. Проверить старые signatures и offsets в нашей `libg.so`; не использовать их, если проверки не совпали.
3. Найти и подтвердить соответствия только минимального набора функций: table registry, JSON/data parsing, village/context construction, replay loading, stepping, result/state readout.
4. Собрать отдельный version profile для 19.32.18 и добиться загрузочного теста + reference/no-op теста на Home Village прежде, чем переходить к Capital.

### C. Capital-specific исследование
1. Получить реальный вход/состояние Clan Capital district battle из APK/runtime, не выводить его из общей схемы village.
2. Проверить, принимает ли общий native replay/context Capital village и Capital roster/building IDs.
3. Если принимает — провести тест одной атаки и проверить score, damage, troop deployment и district-specific rules.
4. Затем проверить две последовательные атаки на один район: что именно переносится в следующую сессию (здания, HP, разрушенные объекты, traps/defenses, army/raid metadata и прочее — состав установить экспериментально).
5. Если общий loader не подходит, использовать найденный harness для Android runtime/table setup, а Ghidra применять только для конкретного отсутствующего Capital пути.

## Источники в проверенном репозитории

- [README](https://github.com/NathanNT/clash-battle-engine/blob/main/README.md)
- [Resident simulation library README](https://github.com/NathanNT/clash-battle-engine/blob/main/tools/clash-replay/README.md)
- [standalone_replay.c](https://github.com/NathanNT/clash-battle-engine/blob/main/tools/clash-replay/standalone_replay.c)
- [replay_document.c](https://github.com/NathanNT/clash-battle-engine/blob/main/tools/clash-replay/replay_document.c)
- [clash_sim.h](https://github.com/NathanNT/clash-battle-engine/blob/main/tools/clash-replay/clash_sim.h)
- [prepare_game.py](https://github.com/NathanNT/clash-battle-engine/blob/main/tools/clash-replay/prepare_game.py)
- [village-layout.schema.json](https://github.com/NathanNT/clash-battle-engine/blob/main/analysis/schemas/village-layout.schema.json)
- [catalog replay example](https://github.com/NathanNT/clash-battle-engine/blob/main/docs/catalog-replay.md)

Аудит сделан по исходникам текущей публичной ветки `main`, README, дереву файлов, поиску по Capital/District/raid терминам, веткам и доступной истории commits/issues. Сам runtime в рамках этого аудита не запускался; наличие локальных APK, таблиц и Bionic runtime у автора не означает, что эти артефакты доступны нам.


## Проверка возможности запуска в нашей рабочей среде (2026-12-12)

Пользователь разрешил запуск движка в нашей изолированной среде, если это технически возможно. Проверена доступная среда без обращения к игровым файлам:

- Linux x86-64; Python 3.13.5;
- Clang и CMake доступны;
- Docker и ADB отсутствуют;
- локальные APK, `libg.so`, Android userland archive и подготовленные игровые таблицы в рабочем контейнере отсутствуют;
- Android NDK r30 не обнаружен в доступных командах/путях.

Штатный upstream quickstart требует APK 19.32.4, Android NDK r30 и Android x86-64 userland/runtime archive; сам resident worker затем загружает именно Android `libg.so` и таблицы. Поэтому **полноценный native combat engine в текущей среде запустить нельзя**. Наличие обычного Linux x86-64 и Clang не заменяет Android/Bionic runtime и совместимый игровой бинарник.

При этом можно отдельно проверять чистые Python-инструменты, JSON-схемы, viewer/layout-код и изолированные части bridge, если для этого не требуется загрузка игровых бинарников или таблиц. Такие проверки не будут выдаваться за запуск боевого движка. Не предпринимать попыток скачать/подставить чужой APK или использовать несовпадающий `libg.so` ради формального старта.

## Лицензия и история upstream

- `LICENSE` содержит MIT License, Copyright (c) 2026 NathanNT. При заимствовании кода необходимо сохранять copyright notice и текст лицензии в копиях/существенных частях.
- В доступной истории PR обнаружен один закрытый/merged PR #1, который обновляет демонстрационные изображения README. В доступных Issues результатов нет. Это не даёт дополнительного свидетельства Capital combat support.
- Поиск по текущей ветке по `pytest`, `unittest` и `test_` не обнаружил явного набора unit tests. При этом у проекта есть интеграционная проверка reference replay через `verify_reference.py`; отсутствие результатов поиска не доказывает отсутствие всех тестов.

## Практическое решение после проверки среды

1. Не пытаться запускать полный native runtime в текущем контейнере: обязательные зависимости отсутствуют.
2. Продолжить статический аудит и безопасные проверки независимых Python/JSON/layout-компонентов.
3. Не портировать bridge на локальную 19.32.18. Для интеграции принять **точную upstream-версию 19.32.4 / build 190032005** как целевую: использовать согласованный комплект APK, `libg.so`, assets и decoded tables именно этой версии.
4. Локальная 19.32.18 остаётся отдельной, нецелевой сборкой; её бинарники и таблицы не смешивать с комплектом 19.32.4.
5. Даже после появления runtime сначала проверять Home Village baseline, затем отдельно доказывать Capital battle path и persistent state между атаками.

Выбор 19.32.4 снимает необходимость адаптировать offsets/signatures под 19.32.18 и даёт максимальный шанс воспроизвести авторский harness без модификации. Он **не доказывает** поддержку Clan Capital: это отдельный обязательный этап проверки.


## Clan Capital balance-version compatibility check (2026-12-12)

### Public balance timeline

The upstream native harness is pinned to Clash client **19.32.4 / build 190032005**, dated 16 November 2026 in the public app-version history. This is substantially newer than the major Clan Capital balance changes that motivated this check.

Relevant official Supercell history:

- **14 September 2023 — September Clan Capital Balance Changes.** Broad Capital combat rebalance: Graveyard/Frost/Lightning spells; multiple Capital defenses; Sneaky Archer, Super Barbarian, Super Giant, Power P.E.K.K.A, Super Dragon, Inferno Dragon, Siege Cart and Mountain Golem. Source: https://supercell.com/en/games/clashofclans/blog/release-notes/september-capital-balance-changes/
- **9 October 2023 — October Update.** Added Goblin Mines, Mega Sparky, Super Miner, Goblin Thrower, Spear Trap and Endless Haste; also increased Capital Hall 8–10 upgrade requirements, increased Capital Gold storage and reduced Capital Jump Spell housing space to 1. Source: https://supercell.com/en/games/clashofclans/blog/release-notes/october-update-full-patch-notes-2/
- **27 February 2024 — February 2024 Update.** A later Capital-specific combat balance adjustment reduced Clan Capital Super Miner HP to 3300 / 3500 / 3700 / 3900 at levels 1–4 (previously 3400 / 3700 / 4000 / 4300). Source: https://supercell.com/en/games/clashofclans/blog/release-notes/february-2024-update-patch-notes/
- **15 June 2026 — Anime Fury Update.** The listed Clan Capital changes concern raid participation restrictions and Capital Treasury, not troop/defense combat stats. Source: https://supercell.com/en/games/clashofclans/blog/release-notes/the-anime-fury-update-is-here/
- **16 November 2026 — Clash of Titans / Town Hall 19.** The published balance changes are overwhelmingly Home Village/Guardian/Builder Base changes; the Clan Capital mention is a ruin/wall visual bug fix, not a Capital combat rebalance. Source: https://supercell.com/en/games/clashofclans/blog/release-notes/the-clash-of-titans-update-is-rolling-out/

The public patch-note search performed for this audit did not identify a later Clan Capital troop/defense/spell combat rebalance after the February 2024 Super Miner HP change. This is a strong public-history indication, not proof that no silent data-only or undocumented change exists.

### Compatibility conclusion

1. **Balance-data age:** 19.32.4 is comfortably later than the documented Capital Jump change (Oct 2023), the broad Sep 2023 Capital rebalance, and the later Feb 2024 Super Miner HP adjustment. It is therefore a promising candidate for matching the publicly documented Capital combat balance through the 2026 client era.
2. **Do not assume exact data identity:** the upstream project pins APK 19.32.4 / code 190032005, whereas this project has APK 19.32.18 / code 190032019. Same 19.32 family and later release do not establish byte-for-byte identical tables or native layouts.
3. **Native compatibility:** upstream offsets, signatures and structure layouts remain build-specific. Do not load 19.32.18 with the 19.32.4 bridge without a separate compatibility audit.
4. **Capital engine support:** balance chronology does **not** establish that the upstream harness can execute Clan Capital battles. Its documented reference replay and battle workflow are Home Village; no Capital replay/battle path has yet been evidenced. This is still the decisive unknown.
5. **Next static verification:** inspect the upstream 19.32.4 decoded combat data for the Capital Super Miner HP values above, Jump Spell housing space, and the September 2023 spell/defense values. This checks data provenance without launching the game. Then continue tracing whether the native API exposes Capital-specific battle setup, persistent district state, and raid-spell carryover.

**Working decision (superseded):** 19.32.4 was initially retained as a promising historical balance candidate, not as a proven drop-in Clan Capital engine.

### Project decision: adopt the upstream 19.32.4 baseline

The project will use the exact Clash of Clans **19.32.4 / build 190032005** artifact set expected by `NathanNT/clash-battle-engine`, rather than porting the bridge to the locally available 19.32.18 APK. The generator's target balance is the 2026-era balance represented by this client; being on the newest possible patch is less important than having a reproducible, internally consistent engine/data set.

Operational rules:

- Use APK, `libg.so`, assets and decoded logic/CSV tables from the **same 19.32.4 build**. Never mix them with 19.32.18 files.
- Keep the 19.32.18 APK as a separate reference only; it is not the integration target.
- First reproduce the upstream Home Village reference test with the exact 19.32.4 package.
- Then test whether the native battle path accepts Clan Capital districts, Capital troops/spells/defenses and the correct battle setup.
- Finally verify persistent district damage/state and raid-spell carryover across sequential attacks.

This decision removes the version-porting problem, but it does **not** establish Clan Capital support. The Capital-specific entry point and multi-attack state remain mandatory proof points. Do not treat Home Village replay success as evidence of Capital support.


## Upstream 19.32.4 runtime preparation and Capital gate (2026-12-12)

A deeper read of the pinned upstream quickstart and adapter established the exact artifact identity and an explicit mode restriction.

### Exact APK identity

The upstream `tools/village-viewer/game_version.py` pins:

- APK: Clash of Clans **19.32.4**, version code **190032005**.
- APK SHA-256: `99b5441d2a85602801d3eedb14f37240641716f6e295c1c8a8dac5809d210bb0`.
- Embedded content version: `19.32.2`.
- Content fingerprint SHA-1: `0f8af5ebc59dc7b88f884643c1fb8b57928113d6`.

The upstream setup guide links the exact universal APK via APKMirror:
https://www.apkmirror.com/apk/supercell/clash-of-clans/clash-of-clans-19-32-4-release/clash-of-clans-19-32-4-2-android-apk-download/

The APK is not bundled as a normal game binary in the engine checkout. `prepare_game.py` verifies the whole APK SHA-256 and then checks the embedded content fingerprint; a same-version APK with a different digest is rejected. Therefore only the exact pinned file is suitable.

### Native runtime prerequisites

For Linux x86-64, upstream documents:
- Python 3.11+;
- Android NDK r30 to compile the bridge (or the checked-in verified worker/bridge binaries);
- Docker;
- an Android 14 / API 34 x86-64 Bionic userland archive, normally created from a dedicated offline userdebug emulator using ADB and `su 0`.

The expected archive path is `.tools/game-runtime/android-api34-x86_64.tar`. It is not a generic Linux rootfs. The bridge loads Android `libg.so` and its Android dependencies inside that Bionic environment.

### Important discovery: current upstream battle adapter explicitly requires Home Village

In `tools/village-viewer/local_replay.py`, `build_replay(...)` checks `scene["playArea"]` and raises `MessageError("requires_home_village")` when it is absent. This is an explicit Home Village gate in the currently documented replay adapter, not merely a lack of examples. The native worker may still contain reusable lower-level combat routines, but the existing high-level adapter does not accept a Clan Capital district scene as-is.

Therefore the work splits into two separate outcomes:
1. Reproduce the upstream Home Village reference test to validate the 19.32.4 runtime and native bridge.
2. Build or discover a Capital-specific input adapter/context path. Do not expect the stock Playground replay endpoint to run Capital battles without changes.

### Execution attempt in the available workspace

The current execution container was rechecked:
- Linux x86-64 and Python 3.13.5 are present;
- Clang and CMake are present;
- Docker and ADB are absent;
- no APK, Android userland archive, or prepared runtime bundle is mounted.

Consequently, the exact reference test cannot be executed in this container today. No APK or native game library was downloaded or executed, and no success is claimed. This is an environment prerequisite blocker, not a failure of the 19.32.4 engine.

**Next technical step:** keep the pinned APK identity above, then inspect the upstream reference fixtures, bridge initialization path and Capital data tables to define the smallest separate Capital adapter contract. The first runtime run can happen once the required Android userland archive and exact APK are available in an execution environment with Docker (or a dedicated offline Android x86-64 VM with ADB).

## Native registry и возможный Capital path: дополнительный статический аудит (2026-12-12)

Повторно разобраны `standalone_replay.c`, `replay_document.c`, `prepare_game.py`, `prepare_release.py`, `build_game_database.py`, `local_replay.py` и `clash_sim.h` upstream-проекта на HEAD `383138dd136900241a911db94d4d93d47d128e85`.

### 1. Загрузка таблиц не зашита под Home Village

В `standalone_replay.c::initialize_tables()` движок сам возвращает массив `TableDescriptor` через native `describe_tables()`. Bridge проходит по этому массиву и принимает все descriptors, у которых:

- `kind == 0`;
- путь начинается с `logic/` или `csv/`.

Для каждой найденной локальной таблицы bridge вызывает native CSV parser и регистрирует результат по `entry->slot`. Затем связывает ссылки для слотов 0–126 (кроме 32), финализирует слот 3 и завершает registry. Обязательными для успешного старта объявлены только слоты 0, 3, 9, 11, 13, 16 и 17.

**Вывод:** сам механизм регистрации таблиц общий и не содержит явного списка только Home Village-таблиц. Это делает вероятным, что Capital-таблицы могут загружаться тем же механизмом, если они присутствуют среди native descriptors и их файлы доступны. Но это пока не подтверждено фактическим APK: отсутствующие файлы просто пропускаются, а код не проверяет наличие полного Capital-набора.

### 2. Подготовка данных извлекает больше, чем использует текущий viewer

В `tools/game-data/prepare_release.py::extract()` из APK декодируются все верхнеуровневые `assets/logic/*.csv` и `assets/csv/*.csv`; также копируются `assets/assets.scdb` и все `assets/*.scindex`. Извлечение не ограничено таблицами Home Village.

В `prepare_game.py::prepare_database()` в отдельную lossless game database передаются только decoded `logic/*.csv`. Клиентские CSV остаются в decoded/client и не попадают в эту базу автоматически.

В `build_game_database.py` есть alias `capital_characters -> capital_troops`, но он не доказывает, что в 19.32.4 таблица существует или что combat adapter умеет использовать эти записи. Alias находится в общем механическом exporter-е и не реализует боевые правила.

**Следствие:** инвентаризацию нужно делать по полному release manifest и decoded logic + client CSV, а не только по `game_database/` или интерфейсу viewer. Отдельно проверять asset indexes и native table descriptors.

### 3. Ограничения находятся в адаптере и command bridge

- `local_replay.py::build_replay()` отклоняет scene без `playArea` ещё до подготовки replay document. Это явный Home Village gate Python adapter-а.
- `replay_document.c::read_info()` требует корневые `level`, `defender`, `attacker`, `calendar`, `globals`, `end_tick` и `cmd`. Это контракт текущего replay adapter-а, а не доказанный универсальный контракт любого native battle mode.
- `replay_api()` использует native `construct_village`, `construct_avatar`, `construct_context`, `load_replay` и `step_context`. В исследованных вызовах нет явного параметра `village_type`, `district_id` или `raid_mode`.
- Текущая live-команда размещения войск ограничена ID диапазоном 4,000,000–4,999,999. `valid_live_command()` разрешает для placement группу 4, для spells группу 26, а для hero-команд группу 28. Это ограничения реализованного live API; пока не установлено, совпадают ли с ними идентификаторы Capital troop/spell и команды Capital.
- Наблюдатели мира читают структуры по фиксированным offsets и используют векторы Home Village buildings/traps/actors. Даже при успешном старте Capital context сбор наблюдений потребует отдельной проверки.

### 4. Что это меняет в гипотезе

Теперь есть более сильное основание считать, что **общая native table registry и, возможно, часть battle runtime могут быть переиспользованы для Clan Capital**. Однако пока нет доказательства, что текущий `load_replay()` создаёт Capital battle world, что Capital-команды проходят native validation или что итоговый score соответствует правилам Raid Weekend.

Не делаем вывод «движок не поддерживает Столицу». Также пока не делаем вывод «достаточно убрать `requires_home_village`».

### 5. Следующая проверка — инвентаризация реального APK 19.32.4

Для точного списка таблиц и нативных идентификаторов нужен сам pinned APK с SHA-256 `99b5441d2a85602801d3eedb14f37240641716f6e295c1c8a8dac5809d210bb0`. В доступной рабочей среде APK, decoded tables и runtime bundle не смонтированы; поэтому фактическое содержимое APK и строки `libg.so` здесь не анализировались.

Как только артефакт доступен в рабочей среде, инвентаризация должна сохранить отдельный отчёт с:
1. полным списком `assets/logic` и `assets/csv` таблиц, размеров и SHA-256;
2. Capital-related именами таблиц и записями (не только строковыми совпадениями, но и схемами/ID);
3. записями Capital troop/building/spell и полями `VillageType`, production, deploy, targeting, housing и level;
4. содержимым `.scindex` и связями с Capital assets;
5. строками/символами из x86_64 и ARM64 `libg.so` с указанием ABI и хеша;
6. поиском функций и command IDs, связывающих найденные данные с созданием мира, размещением, боевым циклом и расчётом результата.

До появления этих артефактов никакие числовые ID, имена Capital-таблиц и offsets не предполагать и не заносить как установленные факты.



## Уточнение архитектуры upstream: native engine vs самописная обвязка (2026-12-12)

Повторная проверка README, `tools/clash-replay/clash_sim.py`, `standalone_replay.c` и `prepare_game.py` уточнила происхождение компонентов:

- `libg.so` — оригинальная Android-библиотека Clash of Clans, извлекаемая из точного APK. Именно её адресное пространство получает bridge через `dlopen`, находит `JNI_OnLoad` и вызывает функции по build-specific offsets.
- `libclash_sim.so` — не игровая библиотека Supercell и не самостоятельная реализация боевой логики. Это собственная shared library проекта, компилируемая из `standalone_replay.c` с помощью Android NDK. Она реализует bridge/API к оригинальной `libg.so`.
- `replay-worker` — собственный resident worker, который линкуется с `libclash_sim.so`.
- Python API управляет worker и формирует replay/live-запросы.

README прямо сообщает, что автор начинал с детерминированного C++ simulator, где правила юнитов и защит приходилось реализовывать заново, но затем перешёл на native combat library; старый C++ simulator находится в archive branch. Следовательно, называть текущую версию полностью самописным боевым движком некорректно: самописны интеграция, адаптер, worker и инструменты; симуляция вызывается из оригинального кода игры.

### Новые ограничения и признаки Capital

- `clash_sim.py::ReplaySession.step_to()` ограничивает live deployment ID диапазоном 4,000,000–4,999,999 и координатами поля 50×50; текст ошибки прямо называет его main-village range. Это ограничение текущего API, не доказательство диапазона всех внутренних native-команд.
- `local_replay.py::build_replay()` отклоняет scene без `playArea` как `requires_home_village`.
- Поиск по текущей ветке `clan_capital` находит поле в общей JSON schema village layout; `capital_troops` встречается как alias экспортёра данных `capital_characters -> capital_troops`. Эти признаки показывают лишь осведомлённость формата/экспортёра о Capital-данных.
- Поиск по `district_id` не выявил соответствующего пути в текущем коде. В исследованных native replay вызовах не обнаружен явный аргумент district/raid mode.

### Уточнённый вывод

Самописность upstream проекта сама по себе не является аргументом против Capital: текущая версия использует оригинальную игровую `libg.so`, а не только авторский C++ simulator из archive branch. При этом доказательств, что авторский bridge умеет создавать и вести Clan Capital battle context, пока нет. Корректная формулировка статуса: **оригинальная библиотека игры потенциально содержит нужную логику; upstream bridge документирован и проверен для Home Village; Capital combat path остаётся непроверенным**.

Следующая наиболее информативная проверка — получить точный APK 19.32.4, проверить его SHA-256, инвентаризировать таблицы/ресурсы и исследовать descriptors и строки обеих ABI `libg.so`. Без самого APK нельзя достоверно утверждать, какие Capital-таблицы и функции реально присутствуют в этой сборке.


## Дополнительный аудит инструментов upstream (2026-12-12)

Проверены инструменты в `tools/game-data/`, `tools/clash-replay/`, `tools/share-link-resolver/` и отдельные схемы/адаптеры `tools/village-viewer/`. Цель — найти переиспользуемые механизмы извлечения Capital-данных и определить, где именно заканчивается общая модель данных и начинается Home Village-only логика.

### 1. Извлечение и декодирование игровых таблиц

- `tools/game-data/prepare_release.py::extract()` перечисляет верхнеуровневые `assets/logic/*.csv` и `assets/csv/*.csv`, декодирует таблицы и сохраняет provenance, нативные библиотеки, `assets.scdb` и все `.scindex`. Фильтрации только Home Village в этом проходе нет.
- `tools/game-data/decode_logic.py` реализует декодирование контейнера с raw LZMA1: разбирает свойства, размер распакованного потока и необязательный блок `Sig:` длиной 64 байта. Сам скрипт отдельно предупреждает, что наличие подписи сохраняется, но криптографическая проверка подписи не выполняется.
- `tools/game-data/export_combat_data.py` экспортирует декодированные logic CSV в lossless JSONL: сохраняет исходные ячейки, схему столбцов, continuation rows и только консервативные exact-name reference candidates. Он намеренно не применяет наследование continuation rows, не выбирает неоднозначные ссылки и не переводит значения в simulator units.
- `tools/game-data/csv_schema.py` распознаёт типизированную схему по столбцу `Name` и сохраняет исходные строки. Это механический CSV parser, а не интерпретатор игровых правил.
- `tools/game-data/build_game_database.py` строит по одной JSON-сущности на запись, сохраняя исходные поля, явные level markers, типизированные scalar values и происхождение данных. В нём есть alias `capital_characters -> capital_troops`; это лишь правило имени папки экспортёра, а не доказательство конкретного набора Capital-таблиц в APK или поддержки их боёв.

**Следствие:** эти инструменты полезны для полной инвентаризации 19.32.4, включая потенциальные Capital-таблицы. Нельзя ограничиваться готовой папкой `game_database`: исходные client CSV и индексы также должны оставаться в поле исследования.

### 2. Важная оговорка о старых defaults

Некоторые standalone defaults в `build_game_database.py` и `publish_decoded_csv.py` всё ещё указывают на базовый экспорт 18.600.5. Текущий путь `prepare_game.py` для 19.32.4 передаёт в функции актуальные пути и provenance явно. Поэтому для целевой сборки нельзя запускать старые standalone defaults вслепую: нужно следовать orchestration из `prepare_game.py` либо передавать все входы и метаданные явно.

### 3. Индексы ресурсов и FlatBuffers

`tools/game-data/inspect_scindex.py` разбирает структуру `.scindex`: UUID table, filename aliases, именованные группы записей и содержащиеся в них FlatBuffers. Для 19.32.4 учитывается padding, закодированный в length word. Парсер проверяет границы, offsets и структуру FlatBuffer, но неизвестным полям намеренно не назначает семантику. При наличии `assets.scdb` он также может связывать asset filename с UUID и logical path.

**Следствие:** это перспективный инструмент для связывания найденных в CSV имен/символов Capital-объектов с ресурсами. Сам по себе вывод структурных полей не доказывает назначение неизвестного FlatBuffer-поля.

### 4. Общая layout schema уже допускает Capital

В `analysis/schemas/village-layout.schema.json` явно разрешены:
- `village_type = clan_capital`;
- `placed_object.kind = capital_object`;
- стандартные записи объектов с source table, GlobalID, координатами, уровнем и дополнительными wire fields.

Это более широкая модель формата, чем текущий Home Village viewer. Однако схема только разрешает представить такую запись; она не реализует получение Capital layout, district rules или боевой контекст.

### 5. Layout resolver и downstream ограничения

- `tools/share-link-resolver/jcl_layout.py` проверяет resolver record по общей схеме и присоединяет определения сущностей по точной паре source table + GlobalID, с provenance и отдельными runtime aliases. Он сохраняет исходный resolver record и неизвестные поля, не подменяя их догадками.
- `tools/share-link-resolver/synthetic_village.py` строит синтетические варианты уровней из JCL, но его текущая логика явно Home Village: для валидного synthetic village требуется ровно одна запись `buildings:Town Hall`; уровни зданий/ловушек и прогрессия завязаны на Town Hall.
- `tools/village-viewer/local_replay.py::build_replay()` отдельно требует `scene["playArea"]` и отвергает сцены без неё с `requires_home_village`. При сборке replay он также переносит объекты только в коллекции `buildings` и `traps`, требует ровно одну Town Hall и использует Home Village replay template.

**Вывод:** resolver/JCL слой потенциально может быть полезен как основа для lossless представления Capital layout, но synthetic progression, scene-to-replay adapter и battle template остаются Home Village-specific. Нельзя считать, что одного расширения JSON schema достаточно для Capital.

### 6. Приоритет следующих проверок

1. На точном APK 19.32.4 получить полный список logic/client CSV и проверить наличие/схемы Capital-related таблиц; отдельно проверить фактическое содержимое таблиц `capital_characters` и связанных сущностей, если они присутствуют.
2. Запустить `inspect_scindex.py` на всех индексах и связать кандидаты ресурсов с CSV по точным именам/UUID, не приписывая неизвестным полям семантику.
3. Отдельно проследить, как resolver получает `village_type`, GlobalID и wire fields для реального Clan Capital district, если такой capture можно получить.
4. Не менять Home Village adapter заранее. Сначала установить Capital входной формат, состав district world и native battle initialization contract.

**Новый рабочий вывод:** в upstream есть полезные универсальные data-ingestion и lossless layout-enrichment инструменты, а также общая схема, допускающая Capital. Это усиливает перспективу переиспользования data pipeline, но не меняет статус боевого движка: Clan Capital battle execution всё ещё не подтверждён.


## Уточнение: проверка одной Town Hall не является общим ограничением layout (2026-12-12)

После повторного разбора `synthetic_village.py`, `jcl_layout.py` и обеих JSON-схем уточнена формулировка предыдущего аудита.

1. Проверка `len(halls) == 1` находится только в `tools/share-link-resolver/synthetic_village.py::_validate_jcl()`. Она ищет placement, у которого одновременно `data.table == "buildings"` и `data.name == "Town Hall"`, и выдаёт ошибку с текстом `a synthetic home village requires exactly one Town Hall`.
2. Это не общий валидатор всех village/layout. `jcl_layout.py::build_jcl()` валидирует resolver record по `village-layout.schema.json`, обогащает placements и сохраняет исходный resolver record. В этой стадии нет проверки количества Town Hall.
3. Resolver schema явно допускает `village.village_type = clan_capital` и `placed_object.kind = capital_object`. Она не требует наличия Town Hall и не задаёт отдельный Capital Hall/District Hall contract.
4. Ограничение synthetic generator подтверждается также `synthetic-village.schema.json`: выходной `village.village_type` имеет const `home`; генератор записывает `village_type: "home"`, фиксирует Town Hall на целевом уровне и строит progression по колонке `TownHallLevel`. Следовательно, это действительно Home Village-only генератор уровней/прогрессии, но не доказательство того, что исходный resolver/JCL слой отвергает Capital layouts.
5. В `local_replay.py` есть отдельный Home Village-only replay adapter: требование `scene["playArea"]`, перенос только таблиц `buildings` и `traps`, отдельная проверка ровно одной Town Hall с конкретным runtime GlobalID, а также Home Village replay template. Это ограничение боевого адаптера, а не формата layout resolver.

### Что это меняет

Предыдущую формулировку «resolver/JCL слой потенциально может быть полезен как основа для lossless представления Capital layout» оставляем, но усиливаем: **общая resolver schema прямо допускает Clan Capital и Capital objects; JCL enrichment не содержит проверки Town Hall.** Значит, реальный Capital resolver record потенциально может пройти общий schema/JCL pipeline, если соответствующие source tables/definitions доступны в версии базы и runtime aliases.

При этом в текущем upstream поиске:
- `clan_capital` найден только в общей resolver schema;
- `capital_object` найден только как допустимое значение `kind` в той же schema;
- `capital_troops` найдено только в alias экспортёра `capital_characters -> capital_troops`;
- явных реализаций `District Hall`, `Capital Hall`, Capital-specific scene generation или `playArea` mapping не найдено.

**Новый точный статус:** общий формат resolver/JCL не закрывает дверь для Clan Capital; synthetic progression и local replay adapter остаются явно Home Village-only. Наличие работающего Capital resolver path, фактического набора Capital tables и Capital battle context пока не доказано. Следующий сильный тест — получить реальный resolver record с `village_type: clan_capital` и проверить его прохождение через schema + `build_jcl()`, не пропуская его через `synthetic_village.generate()`.


## Проверка Playground viewer и плана fork/запуска (2026-12-12)

Повторно проверены актуальные `README.md`, `tools/village-viewer/README.md`, `preview.py` и launcher `run_linux.sh`.

- В корневом README встроены две демонстрации: GIF атаки на Town Hall 17 и top-down изображение той же Home Village. Это не скриншоты Clan Capital.
- `tools/village-viewer/README.md` описывает Clash Playground как браузерный viewer и интерфейс для live/planned combat. В качестве bundled content указаны 15 деревень Town Hall 7–19.
- `preview.py` загружает village из каталога `examples/villages`, строит сцену с общим полем 50×50 и геометрическими markers; preview API отдаёт пустой defense catalogue. Это облегчённый layout preview, а не боевой runtime.
- Full application использует те же 15 bundled villages и подключает resident engine для Home Village attack flow. В инструкции по атаке прямо фигурируют Town Hall, Home Village army composition, siege machines и Home Village progression.
- Launcher требует Linux x86-64/WSL2 и Python 3.11+. Полный боевой запуск дополнительно требует pinned APK 19.32.4, Android x86-64 runtime/Bionic archive и Docker либо Android x86-64 VM через ADB.

**Вывод по GUI:** у upstream действительно есть полноценный браузерный интерфейс Clash Playground, но проверенная документация и bundled examples показывают Home Village. Наличие отдельного экрана Clan Capital в текущем upstream не подтверждено. Если в стороннем/ранее показанном изображении виден интерфейс Capital, его происхождение нужно установить отдельно; нельзя автоматически считать его частью этого Playground.

**План:** сначала создать отдельный GitHub fork upstream без изменений; затем на ноутбуке клонировать fork и выполнить сначала лёгкий preview (без APK/Android runtime), после чего — только при наличии всех pinned prerequisites — готовить full application и запускать штатный Home Village reference test. До завершения baseline не менять код, fixtures, версии и runtime. Fork должен оставаться отдельным от `Clash-Base-Generator`; при заимствовании кода сохранить MIT LICENSE и copyright notice.


## Проверка native attack JSON на признаки Clan Capital (2026-12-12)

Перед форком проверены `examples/reference-19.32.4/attack.json`, `tools/clash-replay/replay_document.c`, `tools/clash-replay/README.md` и генератор `tools/village-viewer/local_replay.py` в upstream HEAD `383138dd136900241a911db94d4d93d47d128e85`.

### 1. Что реально находится в reference JSON

Верхний уровень документа содержит только восемь ключей:

- `level`
- `attacker`
- `defender`
- `end_tick`
- `timestamp`
- `cmd`
- `calendar`
- `globals`

В рекурсивном поиске по самому JSON не найдено ни одного имени поля или строкового значения с `capital`, `district`, `raid` или `village_type`. На верхнем уровне нет типа деревни/района и отдельного Capital/Raid metadata block.

`level.buildings` содержит только один fixture-объект Town Hall (GlobalID 1000001); `attacker` и `defender` используют Home Village avatar-поля, включая `town_hall_lvl`, `castle_*`, `sieges`, `pets`, `hero_*` и Home Village hero lineup. В `cmd` одна команда размещения юнита с ID 4000013 и координатами native grid. Это явно минимальный Home Village reference fixture, а не Capital attack sample.

Важно: отдельный файл `extracts/derived/offline-replay-19.32.4/th19-yeti9-local.json` указан в README как same-build native template, но он является локальным derived artifact и не входит в checked-in tree. Проверяемый публичный fixture `examples/reference-19.32.4/attack.json` использует тот же replay document contract; нельзя выдавать его за содержимое отсутствующего derived файла байт-в-байт.

### 2. Что требует native replay parser

`replay_document.c::read_info()` требует объекты `level`, `defender`, `attacker`, `calendar`, `globals`, числовой `end_tick` и массив `cmd`; `timestamp` считывается с fallback -1. В этой проверке нет проверки `village_type`, `district_id`, Capital Hall или Raid Weekend.

`prepare_input()` сериализует весь `level` и передаёт его в native `set_level()`, отдельно создаёт attacker/defender avatars и разбирает команды. Это интересный признак потенциально широкого native data contract: сам C adapter не перечисляет все поля level и не фильтрует их по типу деревни. Но из этого нельзя заключить, что native loader умеет интерпретировать Capital district state.

В adapter также есть необязательный ключ `level.direct2`, который читается как boolean и включает вызов native `set_direct_attack()`. В проверенном fixture ключ отсутствует. По коду это переключатель direct-attack path; нет оснований считать его Capital-флагом.

Корневой `battleModifier` отдельно разрешается в data row. Это общий battle modifier hook, не Capital marker.

### 3. Где видна Home Village специализация

`local_replay.py::build_replay()` явно:
- требует `scene["playArea"]`, иначе возвращает `requires_home_village`;
- переносит placements только из source tables `buildings` и `traps`;
- распознаёт Home Village Hero Hall/Hero Flag и Town Hall;
- требует ровно одну Town Hall и записывает её уровень в `defender.town_hall_lvl`;
- формирует обычные attacker deployments через Home Village troop/army adapter.

То есть **producer текущего replay JSON в Playground — Home Village-only**, даже если нижний parser принимает более общий JSON object.

### 4. Что показывает поиск Capital-терминов

Поиск по текущей upstream ветке:
- `clan_capital` найден в общей `village-layout.schema.json`;
- `capital_object` найден там же как допустимый kind placement;
- `direct2` найден только в `replay_document.c`;
- `district` и `Raid Weekend` не дали реализаций в текущем коде.

Это согласуется с предыдущими выводами: общая layout schema знает о Capital как о возможном типе данных, но replay harness и его producer не демонстрируют Capital-specific combat path.

### 5. Вывод и следующий тест

**Native replay envelope выглядит потенциально расширяемым, но Capital-совместимость не доказана.** Отсутствие Capital-флагов в Home Village JSON — ожидаемо и само по себе не является отрицательным тестом. Более интересен факт, что parser сериализует весь `level` и передаёт его native loader без явного ограничения на тип деревни. Однако сам документ всё равно содержит Home Village attacker/defender model, а Playground producer жёстко привязан к Home Village.

Перед попыткой адаптации нужно получить реальный Capital battle/replay input (или зафиксированный native context/state из Capital атаки) и сравнить:
1. структуру `level` и дополнительные поля;
2. district/capital world objects и их source tables/GlobalIDs;
3. attacker roster, deployment commands и spells;
4. globals/calendar/modifier/auxiliary parameters;
5. native loader result и поведение score/damage после одной атаки.

Не добавлять выдуманные `capital=true` или `district_id` в fixture: пока ни один такой ключ не подтверждён исходным форматом. Не менять Home Village baseline.

Источники upstream:
- [reference attack.json](https://github.com/NathanNT/clash-battle-engine/blob/383138dd136900241a911db94d4d93d47d128e85/examples/reference-19.32.4/attack.json)
- [replay_document.c](https://github.com/NathanNT/clash-battle-engine/blob/383138dd136900241a911db94d4d93d47d128e85/tools/clash-replay/replay_document.c)
- [local_replay.py](https://github.com/NathanNT/clash-battle-engine/blob/383138dd136900241a911db94d4d93d47d128e85/tools/village-viewer/local_replay.py)
- [clash-replay README](https://github.com/NathanNT/clash-battle-engine/blob/383138dd136900241a911db94d4d93d47d128e85/tools/clash-replay/README.md)


## Углублённая проверка границы между replay parser и Home Village adapter (2026-12-12)

Повторно прослежены вызовы в `replay_document.c`, producer `local_replay.py` и viewer server `serve.py`.

### Native parser / bridge

- `read_info()` проверяет наличие основных узлов replay document: `level`, `defender`, `attacker`, `calendar`, `globals`, `end_tick`, `cmd`. `timestamp` считывается с fallback.
- `prepare_input()` вызывает `set_level(village, serialize_node(level, ...))`: bridge не раскладывает внутренние коллекции `level` по жёстко заданному списку и передаёт сериализованный объект native loader.
- `attacker` и `defender` при этом отдельно загружаются через native avatar loader из JSON-узлов.
- Опциональный корневой `battleModifier` преобразуется в data row через `resolve_data_row()`.
- Опциональный `level.direct2` включает `set_direct_attack(world, 1)`. В коде нет связи этого ключа с Clan Capital; считать его Capital-флагом нельзя.
- Native replay load также передаёт auxiliary record; комментарий в коде называет пустой auxiliary record обычным recorded Home Village route. Это ещё одна область, которую надо будет сравнить с реальным Capital input.

### Producer / viewer

`local_replay.py::build_replay()`:
- требует scene `playArea`, иначе `requires_home_village`;
- загружает Home Village template;
- очищает `level.buildings`, `level.traps`, `level.heroFlags` и строит их заново;
- допускает только source tables `buildings` и `traps` для обычных placements; остальные объекты приводят к `unsupported_placement`, кроме отдельно распознаваемых Home Village hero structures/flags;
- требует ровно одну Town Hall и переносит её уровень в `defender.town_hall_lvl`;
- заполняет attacker из Home Village army composition / deployment adapter.

`serve.py` дополнительно проверяет `playArea` в recording replay route. Поэтому не только обычный planned/live producer, но и видимый recording path в текущем viewer ограничен Home Village.

### Поиск Capital в репозитории и вопрос автору

Повторный поиск по всей доступной индексированной ветке на `capital`, `Capital Hall`, `capital_characters`, `district`, `Raid Weekend` не обнаружил Capital battle implementation или Capital replay fixture. Подтверждены только:
- общие schema enum `clan_capital` и `capital_object`;
- alias `capital_characters -> capital_troops` в экспортере database.

GitHub Issue #2 `Clan Capital Support` остаётся открытым, комментариев пока нет (проверено 2026-12-12).

### Решение по следующему эксперименту

Нужен реальный документ/снимок входа именно во время атаки на район Clan Capital. В публичном upstream такого fixture не найдено. Не следует конструировать его из Home Village JSON и добавлять вымышленные поля. Когда появится реальный input, сначала сделать read-only structural diff против `attack.json`, затем проверять, какие отличия принимает native parser и где потребуется отдельный Capital producer/adapter.

До получения такого входа статический аудит достиг границы доказательности: **общий native loader остаётся перспективным, но Capital battle path не подтверждён**.


## Поиск готовых средств захвата и описаний сетевого протокола Clan Capital (2026-12-12)

Проверены публичные проекты и документация по сетевому протоколу Clash of Clans: `clugh/coc-messages`, `clugh/cocdp`, `SC-DevTeam` (Pinocchio, GDumper, node-coc-proxy), а также Barchomat.

### Что найдено

1. **`clugh/coc-messages`** содержит JSON-описания клиентских, серверных и компонентных сообщений CoC. README описывает PDU как integer message ID + binary payload; JSON-файлы задают структуру payload. Это потенциальная основа для идентификации сообщений, но опубликованная коллекция старая и не подтверждена для клиента 19.32.4/19.32.18. Источник: https://github.com/clugh/coc-messages
2. **`clugh/cocdp`** документирует исторический пакетный заголовок: 2-byte message ID, 3-byte payload length, 2-byte version, затем encrypted message. Его wiki прямо предупреждает, что описанные там криптографические методы больше не работают с современными играми Supercell. Следовательно, формат полезен как историческая отправная точка, но не как готовая актуальная инструкция. Источники: https://github.com/clugh/cocdp и https://github-wiki-see.page/m/clugh/cocdp/wiki/Protocol
3. **SC-DevTeam** публикует инструменты для reverse engineering игр Supercell: Pinocchio, GDumper, SCKeys, node-coc-proxy и coc-patcher. В частности, README `node-coc-proxy` говорит о поддержке «new encryption», но уточняет, что проект пока выводит расшифрованные payloads в hex и не содержит добавленных message definitions. Репозитории имеют историю обновлений 2017 года; совместимость с актуальной игрой не доказана. Источники: https://github.com/SC-DevTeam и https://github.com/SC-DevTeam/node-coc-proxy
4. **Barchomat** описывает старую proxy/server архитектуру для наблюдения сообщений CoC, сбора разведанных layout и анализа потоков через tcpflow; проект ссылается на JSON packet definitions. Это подтверждает, что подобный сетевой анализ уже проводился, но не даёт готового актуального Capital capture recipe. Источник: https://github.com/sir-barchable/barchomat
5. **Актуальной публичной спецификации Clan Capital Raid messages или проверенного Capital battle capture** в найденных материалах не обнаружено. Найденные определения относятся к общему/историческому протоколу CoC; Capital-specific message IDs, поля district state, attack commands и persistent-damage payload не подтверждены.

### Практические последствия для захвата

- Не считать mitmproxy основным инструментом до проверки типа транспорта. Он полезен для HTTP(S), но CoC исторически использует собственный бинарный игровой протокол; для не-HTTP TCP нужен packet capture (например, Wireshark/tcpdump) и последующий протокольный разбор.
- Первый безопасный этап — пассивно записать сетевой обмен собственного устройства во время обычного входа в Clan Capital, открытия вражеского района и одной атаки. Сохранить исходный PCAP без изменений и отдельно отметить временные метки этих действий.
- Сначала определить endpoints, transport, размеры/частоту пакетов и видимость handshake. Если payload зашифрован, не пытаться трактовать случайные байты как поля JSON. Затем проверить, подходят ли старые message definitions и инструменты GDumper/SCKeys к наблюдаемой версии протокола.
- mitmproxy можно оставить дополнительным тестом для HTTP(S)-соединений. Его CA расшифровывает TLS только если клиент доверяет CA; certificate pinning препятствует обычному MITM. Источники: https://docs.mitmproxy.org/stable/concepts/certificates/ и https://docs.mitmproxy.org/stable/howto-ignoredomains/
- Сохранять оригинальный capture приватным: сетевой дамп может содержать идентификаторы аккаунта, сессионные данные и токены. Для публикации/совместного анализа создавать отдельную обезличенную копию.

### Статус

**Подтверждено:** у CoC есть публичные исторические reverse-engineered PDU/message definitions и несколько старых packet capture/proxy инструментов.

**Не подтверждено:** актуальная совместимость этих инструментов с клиентом 19.32.4/19.32.18; наличие отдельного Capital Raid protocol; конкретные Capital message IDs и структуры; возможность расшифровать современный трафик только mitmproxy.

**Следующий эксперимент:** получить пассивный PCAP собственной игровой сессии, включающий открытие района и атаку. Сначала классифицировать транспорт и пакетную последовательность, затем сопоставлять payloads с существующими message definitions. Не конструировать Capital schema до появления реального захвата.


## Стратегическое решение: исследование native Capital engine без сетевого перехвата (2026-12-12)

После оценки сложности получения игрового сетевого capture основной план уточнён.

- Не делать mitmproxy/PCAP обязательной веткой исследования: это дорого по времени, а современный транспорт и шифрование могут сделать результат труднодоступным.
- Сохранить найденные материалы по протоколу как запасной справочник, но не строить на них ближайший план.
- Основная гипотеза остаётся открытой: **UI и high-level adapters Clash Playground не имеют видимой нативной поддержки Clan Capital, однако оригинальная Supercell libg.so потенциально может содержать Capital battle logic.** Это гипотеза, не установленный факт.
- Исследовать два направления параллельно:
  1. дождаться ответа автора NathanNT на GitHub Issue #2 Clan Capital Support;
  2. самостоятельно исследовать оригинальный native engine и data tables, используя существующий upstream harness как основу.
- Не начинать новый самописный симулятор и не считать UI ограничение доказательством engine limitation.
- Сохранить и повторно использовать рецепт запуска upstream harness: точная поддерживаемая сборка Clash of Clans 19.32.4 / build 190032005, согласованный комплект APK + assets/logic/csv, Android x86-64 Bionic runtime (API 34), Android x86-64 VM или Docker environment, подготовка через prepare_game.py, запуск штатного reference replay и проверка воспроизводимости. Не смешивать артефакты разных версий. Полный native runtime не запускать в текущей среде без недостающих Android/Docker prerequisites.
- После получения рабочего baseline Home Village исследовать Capital data path точечно: source tables/GlobalIDs, Capital roster и deployment, native village/context loader, battle initialization, damage/result state и переход между последовательными атаками. Сначала искать признаки в таблицах/бинарнике и call paths; не конструировать неподтверждённый Capital JSON.
- APK-анализ не начинать до отдельного явного сигнала пользователя; при таком сигнале соблюдать ранее согласованный план очистки только временного мусора с сохранением ценных артефактов и provenance.

**Рабочая позиция:** не утверждаем, что Capital поддерживается; не утверждаем, что не поддерживается. Проверяем оригинальный native engine отдельно от интерфейса и producer adapters.


## Upstream update: native Capital/Builder Base path added (2026-12-13)

Автор ответил на Issue #2 и выпустил обновление. Проверенный новый upstream HEAD: 6f169432dece3418b4b1c2862ca298cb229bd646 (commit message: Run Clan Capital and Builder Base trials in libg and add a shared layout gallery). Наш fork MarkShubat/clash-battle-engine был fast-forward обновлён с 383138d до этого HEAD без force push; сравнение показало 6 новых коммитов и отсутствие commits только в форке.

### Что изменилось

- tools/village-viewer/native_trial.py добавляет отдельный producer для kind=capital и kind=builder: registry Capital districts/buildings/traps/troops/spells, board serialization, army and order compilation, spell carry, observations and scoring.
- tools/clash-replay/replay_document.c распознаёт level.capital_district, проверяет district row IDs 70000000..70000008, загружает district record и district HP. Путь включён через CLASH_DISTRICT_REPLAY.
- tools/clash-replay/clash_sim.h, clash_sim.py, replay_worker.c, standalone_replay.c, prepare_game.py и worker обновлены для новой версии bridge. Compatible workers advertise districtReplayVersion: 1.
- resume_district() переносит оставшийся HP зданий и удаляет уничтоженные объекты из следующего raid document; traps также фильтруются по remaining state.
- test_native_trial.py проверяет 45 catalog layouts, deployable cards, Capital spell carry, multi-raid damage resume, board switching and command/placement validation.
- Upstream содержит 30 реконструкций Capital Peak и 15 Builder Base в общей галерее.

### Что это доказывает и что ещё нет

Код Capital path теперь реально существует в upstream, в отличие от предыдущего HEAD. Это снимает неопределённость «есть ли реализация в проекте автора». Но мы ещё не запускали обновлённый suite на локальной машине пользователя, поэтому нельзя заявлять, что все Capital tests уже проходят в нашем runtime или что результаты полностью соответствуют живой игре.

Следующий шаг — bash sim/test_capital_engine.sh из корня Clash-Base-Generator после подготовки актуального bundle через bash sim/verify.sh. Детали и предпосылки: docs/capital_engine_bridge.md.

Источники:
- https://github.com/NathanNT/clash-battle-engine/commit/6f169432dece3418b4b1c2862ca298cb229bd646
- https://github.com/NathanNT/clash-battle-engine/blob/6f169432dece3418b4b1c2862ca298cb229bd646/tools/village-viewer/native_trial.py
- https://github.com/NathanNT/clash-battle-engine/blob/6f169432dece3418b4b1c2862ca298cb229bd646/tools/village-viewer/test_native_trial.py
- https://github.com/NathanNT/clash-battle-engine/blob/6f169432dece3418b4b1c2862ca298cb229bd646/tools/clash-replay/replay_document.c
