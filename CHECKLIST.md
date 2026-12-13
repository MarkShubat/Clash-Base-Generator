# CHECKLIST — общий статус проекта

Единственное место со статусами пунктов `Plan.md`. Общий для всех чатов и локального агента.

**Как работать:** перед началом `git pull` → `PROGRESS.md` → этот файл → нужный этап `Plan.md`.
После работы обновить этот файл и `PROGRESS.md`, закоммитить и запушить. Чего нет в репозитории, того для других чатов нет.

`[x]` — сделано, DoD пройден · `[~]` — сделано частично · `[ ]` — не начато

## Этап 1. Данные и топология
- [~] 1.0 Скелет проекта и окружение
  - [x] структура, `.gitignore`, `requirements.txt`; тесты и импорты проходят в облаке
  - [ ] DoD проверен на ПК пользователя
- [x] 1.1 Распаковка APK и инвентаризация
  - [x] `tools/01_inventory.py` + тест на синтетическом APK
  - [x] запуск на APK 19.32.18 (code 190032019), инвентаризация и `config/game_version.json` заполнены (справочно; база проекта теперь 19.32.4)
  - [x] APK 19.32.4 скачан, sha256 проверен `tools/00_check_apk.py`
  - [x] инвентаризация 19.32.4, хэши `libg.so` записаны
- [~] 1.2 Предварительная классификация файлов APK
  - [x] классификатор `tools/02_classify.py` и синтетические тесты добавлены
  - [~] запуск на APK выполнен; пользователь прислал начало `data/interim/formats.md`
  - [ ] форматы контейнеров подтверждены (LZMA raw пока только гипотеза)
- [~] 1.2A Контракт боевого движка (`docs/battle_contract.md`)
  - [x] исследовательская структура и границы A/B/C описаны
  - [x] изучен внешний reference adapter для Home Village 19.32.4; результаты помечены как ориентир, не как контракт Clan Capital
  - [x] первоначальный аудит upstream зафиксирован; его вывод о неподтверждённом Capital относится к старому HEAD 383138d
  - [x] автор upstream добавил Capital/Builder Base native flow; форк MarkShubat/clash-battle-engine fast-forward до 6f16943
  - [x] локально подтвердить Capital runtime path через bash sim/test_capital_engine.sh (9/9 upstream acceptance tests, 19.32.4, 2026-12-13)
  - [x] (19.32.18, справочно) определить ABI и SHA-256 всех `libg.so` в APK 19.32.18; сравнить ARM64 и x86_64 (см. разделы 9–12 `docs/battle_contract.md`)
  - [x] сравнить нерелятивные relocation symbols; подтвердить Android/Bionic-зависимости
  - [x] зафиксировать решение: ABI пока не выбирать до исследования runtime и загрузочного теста в Android/Bionic-среде
  - [x] compatibility spike на 19.32.4: native harness подготовлен, Home Village reference replay и no-deployment control прошли на машине пользователя (2026-12-13)
  - [x] изучен upstream Capital queue/army/order contract (`native_trial.py`)
  - [x] в upstream присутствуют Capital district battle path и `resume_district()` для persistent damage
  - [~] локально подтверждены Capital/Builder Base trial, damage carry, spell carry и split replay upstream acceptance tests (9/9); отдельный end-to-end `resume_district()` на двух последовательных атаках нашего DH5 layout ещё не выполнен
- [~] 1.3 Источник топологии (`docs/topology_source.md`)
  - [x] источник, коммит и версия дампа записаны
  - [ ] версия дампа сопоставлена с версией APK
  - [ ] локальная копия файлов в `data/raw/dump/`
- [~] 1.4 Пилот: топология района (сделано сразу для всех 9)
  - [x] сетка 50×50 и рельеф
  - [x] начальная зона высадки
  - [x] SVG-карты, сверены пользователем
  - [~] Здания/ловушки и ручное редактирование расстановки
    - [x] Реализован MVP браузерного редактора для всех 9 районов (50×50): каталог, drag-and-drop, перемещение, поворот, удаление, undo, import и export.
    - [x] Каталог содержит 62 здания и 5 ловушек из pinned-таблиц v18.200.9; препятствия намеренно исключены.
    - [x] Геометрическая проверка: границы карты, полное размещение footprint на разрешённой траве, запрет deployment zone и пересечений.
    - [x] Для 64 из 67 объектов есть трассированные SVG; Player House, Large House и Large House2 пока остаются заглушками.
    - [~] Локальное тестирование редактора: пользователь проверил import/export авторской Golem Quarry DH5 базы — 214 placements round-trip идентичны; полный browser QA ещё не завершён.
    - [x] Авторский DH5 fixture сохранён отдельно как отрицательный пример: 4 terrain-conflicting placements / 11 cells; оригинал не исправлять.
    - [x] Добавлен архив вариантов DH5: `invalid/`, `render/`, `engine/`; renderer/native export paths документированы.
    - [x] Добавлено преобразование направлений Log Trap с учётом поворота редактора 90° CW и обратное преобразование на экспорте; пользователь проверил все 4 направления и export/import round-trip.
    - [x] Mine/Mega Mine ground/air проверены: режимы не меняются при повороте и export/import.
    - [ ] Сохранить актуальный пользовательский game-style export в `render/` и native export в `engine/`; проверить native fixture через движок атаки.
    - [ ] Проверка доступности объектов по районам, лимитов количества и остальных игровых правил; MVP пока их не проверяет.
  - [ ] JSON Schema, `is_valid_layout`, автоматические тесты
- [ ] 1.5 `stats.json`
- [~] 1.6 Остальные районы: рельеф и зона высадки есть у всех, остальное по 1.4 нет
- [ ] 1.7 Воспроизводимость (`make data`, тесты)
- 1.8 Запасной план — пока не понадобился

## Этап 2. Оригинальный движок headless
- [~] 2.0 Спайк осуществимости Clan Capital (решает судьбу этапа)
  - [x] формат очереди cmd и вход level разобраны по коду upstream (docs/spike_report.md)
  - [x] upstream добавил native_trial.py, Capital district loader, troop/spell order compiler и resume_district()
  - [x] upstream добавил test_native_trial.py для 45 каталоговых layouts, army cards, spell carry и multi-wave damage
  - [x] локальный wrapper sim/test_capital_engine.sh добавлен в проект
  - [x] прогнать upstream Capital/Builder Base acceptance suite на libg.so 19.32.4 (9/9 passed, 2026-12-13)
  - [x] сохранить в проекте 30 авторских Capital layout examples с районами, уровнями и source URLs; включая Golem Quarry DH5
  - [ ] проверить наш DH5 layout, одну атаку и последовательный перенос повреждений
- [~] 2.1 Окружение запуска
  - [x] скрипты `sim/`: проверка, установка, экспорт userland, запуск эталонного боя
  - [ ] `sim/check_env.sh`: полный отчёт окружения ещё не запускался
  - [x] Docker доступен пользователю без sudo
  - [x] Android API 34 x86-64 userland экспортирован в `clash-battle-engine/.tools/game-runtime/android-api34-x86_64.tar`
  - [x] `sim/verify.sh` прошёл: Home Village reference = 3 stars / 100% / tick 1316; 3 повторных запуска; no-deployment = 0 stars / 0%
- [ ] 2.2 Оффсеты (Ghidra, человек)
- [ ] 2.3 Контракт входа/выхода (уточнение и подтверждение по runtime)
- [ ] 2.4 Roundtrip
- [ ] 2.5 Последовательность атак на одну базу до полного уничтожения
- [ ] 2.6 API
- [ ] 2.7 Корректность harness
- [ ] 2.8 Гибрид (только при низкой скорости)

## Этап 3. Соответствие движка (по необходимости)
- [ ] 3.1–3.3 Реплеи и сравнение

## Этап 4. Пул атак
- [ ] 4.1 Формат сценария
- [ ] 4.2 Базовые сценарии
- [ ] 4.3 Оптимизация высадки
- [ ] 4.4 Отсев сильных
- [ ] 4.5 Адаптивный пул

## Этап 5. MAP-Elites
- [ ] 5.1 Геном
- [ ] 5.2 Пре-фильтр
- [ ] 5.3 Фитнес
- [ ] 5.4 Оси разнообразия
- [ ] 5.5 Архив и эволюция
- [ ] 5.6 Экспорт и визуализация
- [ ] 5.7 Проверка в игре
