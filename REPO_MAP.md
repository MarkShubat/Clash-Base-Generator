# Карта · feature/r22-paired / R27.6 + G2.1

| Задача | Точка входа | Проверка |
| --- | --- | --- |
| Формат базы | [tools/layout.py](tools/layout.py), district_topologies/ | tests/test_layout.py |
| Состояние боя | [sim/run_attack.py](sim/run_attack.py) | tests/test_two_attacks.py |
| Сборка R15 | [Инструкция](docs/R15.md), tools/r15_workflow.py | make release в окружении R15 |
| Действия и демонстрации | [r27/README.md](r27/README.md), r27/seeds27.py | [Пилот](docs/R27-pilot.md) |
| Сверка R27.6 | [Протокол](docs/R27-audit.md), r27/audit27.py | Контроль и снимок отдельно |
| Оценка расстановок | [G0](docs/G0-B35.md), g0/check_b4.py | Слепые пары внутри района |
| Каркасы и библиотека | [G2.1](docs/G21.md), g0/report_g21.py | Повтор с теми же входами |

[Состояние](PROGRESS.md) · [Условия возврата](CHECKLIST.md) · [План и старая карта](Plan.md) · [Исторические решения](docs/DECISIONS.md)
