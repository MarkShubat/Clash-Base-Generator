# Авторские примеры Clan Capital

Источник: [NathanNT/clash-battle-engine](https://github.com/NathanNT/clash-battle-engine), файл
[`tools/village-viewer/web/public-plans.json`](https://github.com/NathanNT/clash-battle-engine/blob/main/tools/village-viewer/web/public-plans.json)
(ветка `main`, снимок на 2026-12-13).

Здесь сохранены все **30 записей Clan Capital** из 45 публичных планов автора.
Формат записей оставлен исходным (`clash-playground-village`): `level`,
`number`, `source` и `project.boards[].items`. Каждая запись содержит
идентификатор района в `boards[].id`, расстановку зданий/ловушек и список
препятствий (`obstacles`).

## Нужный нам пример

**Golem Quarry DH5** — запись `Golem Quarry 5 - 1`:

- Район: `GolemQuarryDistrict`
- Уровень района: 5
- Источник автора: https://clancapitalbases.com/capital-hall-10/golem-quarry-level5/golemquarry5-base1/
- В JSON: найти `"name": "Golem Quarry 5 - 1"`

Это восстановленная автором расстановка из публичного источника, а не
зафиксированная запись реальной атаки и не гарантированно точная копия
текущей игровой базы. Перед использованием проверьте состав объектов,
уровни, ловушки, стены и препятствия. Для нашей задачи это удобный
контрольный layout и образец структуры запроса к native trial.

## Остальные районы

Файл включает планы для Capital Peak, Barbarian Camp, Wizard Valley,
Balloon Lagoon, Builder's Workshop, Dragon Cliffs, Golem Quarry,
Skeleton Park и Goblin Mines. Наличие уровней у разных районов
неравномерное — это ровно те примеры, которые были в исходном каталоге.

## Использование

Это исходные документы редактора автора, не готовые запросы `native_trial.simulate()`.
Для симуляции нужно преобразовать запись в `board` contract движка
(включая district id и корректную привязку terrain/catalogue), затем отдельно
задать `army` и `orders`. Не считать `source` доказательством реального
боевого replay: ссылка указывает на публичный layout-источник.
