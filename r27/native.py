"""Use the E7 native runtime without starting the editor, Drive or a web server."""
import os
from pathlib import Path
import sys
from types import SimpleNamespace


def attach(editor, runtime):
    sys.path.insert(0, str(editor.resolve()/"tools/e7"))
    import prepare
    root = prepare.prepare(runtime.resolve())
    repo = root/"engine"
    os.environ["ENGINE"] = str(repo)
    sys.path[:0] = [str(repo/"tools"/folder)
                    for folder in ("village-viewer","clash-replay","share-link-resolver")]
    import linux_runtime, native_trial, village_editor, clash_sim
    worker = prepare.worker_command(root)
    # Same minimal dependency set as E7. The CLI runs in a dedicated process.
    linux_runtime.local_worker_command = lambda: worker.copy()
    sys.modules["serve"] = SimpleNamespace(
        native_trial=native_trial, village_editor=village_editor, ReplayPool=clash_sim.ReplayPool,
        DATABASE=village_editor.DATABASE, TEMPLATE=repo/"examples/reference-19.32.4/attack.json")
