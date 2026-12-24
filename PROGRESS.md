# Состояние проекта · 23 декабря 2026

- [Карта](REPO_MAP.md) · [Решения](docs/DECISIONS.md) · [История до сокращения](docs/archive/PROGRESS-2026-12-23.md).
- Последняя сборка — [R15](docs/R15.md), paired_recent200_v1. При 3 победах из 200 вес неудач 0,225625. Старт и качество этой сборки в Colab здесь не подтверждены.
- Временная пересборка воспроизводима. Прошли 41 тест пакета и 3 проверки сводки на синтетических данных. Ноутбук в Git и на Drive не менялся.
- Данные на Drive в Clash-Base-Generator/training/R15_multi_v1. Отложенные базы в hall_of_fame/<район>/validation/.
- Следующий шаг после контроля +1024 — проверить импорт R13, windowN, windowWins, failureWeight, ppoTarget и matched на одинаковых базах, режимах и seed. Разобрать validation отдельно.

- perf/r15 объединяет CPU/PPO и экспериментальный GPU batch. 43 теста пакета и 3 проверки сводки прошли. A/B в Colab и проверка CUDA ещё не проводились. Следующий шаг — notebooks/R15_AB.ipynb, затем comparison.json (docs/R15-perf.md).
- Исправлен NameError sha в сборщике A/B. Проверена инициализация статуса.
