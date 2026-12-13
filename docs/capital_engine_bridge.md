# Проверка upstream Clan Capital bridge

**Зафиксированный upstream:** NathanNT/clash-battle-engine commit 6f169432dece3418b4b1c2862ca298cb229bd646 (2026-12-13). Наш fork MarkShubat/clash-battle-engine fast-forward обновлён до того же commit.

## Что появилось в upstream

- tools/village-viewer/native_trial.py — producer для Capital и Builder Base: registry district/building/trap/troop/spell rows, layout serializer, army/order compiler, spell carry, observations and score.
- tools/clash-replay/replay_document.c — Capital district row loader, district HP restoration and native Capital replay path.
- tools/clash-replay/replay_worker.c, clash_sim.h, clash_sim.py, standalone_replay.c, prepare_game.py — updated bridge/worker protocol; compatible workers expose districtReplayVersion: 1.
- resume_district() — transfers remaining building HP and destroyed state to the next raid.
- tools/village-viewer/test_native_trial.py — native acceptance tests for the 45-layout gallery, deployable cards, raid damage carry, spells, board switching and invalid requests.

## Предпосылки

1. Соседний checkout ../clash-battle-engine должен быть на upstream commit 6f16943 или новее.
2. APK 19.32.4, NDK r30 and the prepared game database/bundle must belong to the same pinned build.
3. Home Village baseline should already pass via bash sim/verify.sh.
4. Linux runtime: ../clash-battle-engine/.tools/game-runtime/android-api34-x86_64.tar; alternatively use an offline Android VM and set CLASH_TRIAL_SERIAL.

Не коммитить APK, libg.so, Bionic archive or prepared runtime bundle.

## Запуск

Из корня Clash-Base-Generator:

```bash
git -C ../clash-battle-engine pull --ff-only origin main
bash sim/verify.sh
bash sim/test_capital_engine.sh
```

Если runtime archive находится не в стандартном месте:

```bash
CLASH_TRIAL_RUNTIME=/absolute/path/android-api34-x86_64.tar bash sim/test_capital_engine.sh
```

Для Android VM:

```bash
CLASH_TRIAL_SERIAL=emulator-5554 bash sim/test_capital_engine.sh
```

The wrapper runs the upstream test_native_trial.py suite from the engine checkout. It does not duplicate upstream bridge source in this repository; our project keeps the pinned engine checkout as a sibling dependency, matching the existing sim/env.sh setup.

## Локальный результат (2026-12-13)

Пользовательский запуск `bash sim/test_capital_engine.sh` на целевом runtime 19.32.4 завершился с exit code 0:

```text
Ran 9 tests in 5.634s
OK
```

Прошли все 9 тестов upstream: `test_carry_damage_and_spell`, `test_entire_editor_collection`, `test_every_deployable_card`, `test_firing_directions_and_short_native_pulses`, `test_outpost_restores_only_the_survivor`, `test_powers_change_native_combat`, `test_raid_and_board_switch_in_one_worker`, `test_reject_invalid_placements_and_requests`, `test_split_replay_matches_a_single_native_pass`.

Это подтверждает upstream Capital/Builder Base trial fixtures и проверяемые ими механизмы на локальном runtime. Наш Golem Quarry DH5 layout и end-to-end последовательность двух Raid Weekend атак через `resume_district()` остаются следующими отдельными проверками.

## Авторские примеры расстановок

В `examples/capital/public-plans.json` сохранены 30 Capital-планов из upstream `tools/village-viewer/web/public-plans.json` (снимок 2026-12-13). Сопутствующий `examples/capital/README.md` описывает формат, происхождение и ограничения. В частности, `Golem Quarry 5 - 1` относится к `GolemQuarryDistrict`, DH5; исходная публичная страница: https://clancapitalbases.com/capital-hall-10/golem-quarry-level5/golemquarry5-base1/.

Это реконструкции расстановок из публичных источников, а не реальные replay/attack logs. Они полезны как board fixtures, но не заменяют проверку нашей базы и не должны напрямую передаваться в `native_trial.simulate()` без адаптации к его board/catalogue contract.

## Interpretation

- A passing suite demonstrates that the updated native bridge accepts the upstream Capital/Builder Base trial fixtures in the prepared local 19.32.4 runtime.
- It does not yet prove that our own generated DH5 layout/export is correct or that all live-game Raid Weekend rules are modeled accurately.
- After this suite passes, adapt our own board and army to native_trial.simulate(), then separately test one raid and resume_district() over two raids.
