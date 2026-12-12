# Аудит открытого боевого движка: NathanNT/clash-battle-engine

**Дата аудита:** 2026-12-12  
**Исследуемый проект:** https://github.com/NathanNT/clash-battle-engine  
**Проверенная ветка:** `main`, HEAD `383138dd136900241a911db94d4d93d47d128e85`  
**Наша целевая сборка:** Clash of Clans 19.32.18, version code `190032019`.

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
3. Compatibility spike на 19.32.18 отложить до наличия Android/Bionic runtime и подходящего способа получить/предоставить игровые артефакты в разрешённой среде. Не просить пользователя выполнять локальные команды, пока он сам не предложит вернуться к работе за компьютером.
4. Даже после появления runtime сначала проверять Home Village baseline, затем отдельно доказывать Capital battle path и persistent state между атаками.
