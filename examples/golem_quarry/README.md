# Golem Quarry: образцы

- `valid.board.json` — база DH5 пользователя (214 объектов), препятствия взяты из дампа. Основной вход для
  движка. Геометрия верна; по лимитам лишние 1 Giant Cannon и 2 Wooden Cabin, не хватает 41 объекта.
- `invalid_dh5.author-plan.json` — отрицательный пример: авторский план «Golem Quarry 5 - 1», 4 здания на скалах.
  Планы автора получены распознаванием и в игре не проверялись.
  Источник: `tools/village-viewer/web/public-plans.json` в
  [NathanNT/clash-battle-engine](https://github.com/NathanNT/clash-battle-engine).
