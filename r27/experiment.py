"""Isolated CPU/GPU comparison from a single immutable R26 checkpoint."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

DISTRICTS = ["golem_quarry","barbarian_camp","wizard_valley","balloon_lagoon",
             "builders_workshop","dragon_cliffs","skeleton_park","goblin_mines"]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("root", type=Path)
    ap.add_argument("arm", choices=["baseline","timing","demo","baseline_demo","support"])
    ap.add_argument("--episodes", type=int, default=128)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--control", type=int, default=0)
    ap.add_argument("--demos", type=Path)
    ap.add_argument("--minutes", type=int, default=600)
    ap.add_argument("--editor",type=Path)
    ap.add_argument("--runtime",type=Path)
    a = ap.parse_args()
    if bool(a.editor)!=bool(a.runtime):
        ap.error("--editor and --runtime must be used together")
    if os.getenv("R27_AUDIT") not in (None,"validation","execution","armies"):
        ap.error("Unknown R27_AUDIT")
    if (a.arm.endswith("demo") or a.arm=="support" or os.getenv("R27_AUDIT") in ("execution","armies")) and not a.demos:
        ap.error("--demos required")
    trainer = Path(__file__).resolve().parent/"trainer"
    if trainer.is_dir():
        sys.path[:0] = [str(trainer),str(trainer/"tools")]
    if a.editor:
        from native import attach
        attach(a.editor,a.runtime)
    if not os.getenv("ENGINE"):
        ap.error("Provide --editor and --runtime or an initialized ENGINE")
    if a.episodes < 16 or a.episodes % 16 or a.workers < 1 or a.control < 0 or a.control % 16:
        ap.error("Invalid episode or worker count")
    root = a.root.resolve()
    path = root / ("R27_"+a.arm)
    if path.resolve() != path or root == a.source.resolve().parent or path in a.source.resolve().parents:
        ap.error("Use a separate experiment root")
    os.environ.update(R27_ARM=a.arm, R9_DIR=str(path), R9_WORKERS=str(a.workers),
        DISTRICTS=json.dumps(DISTRICTS), R9_MODE="train", R9_MINUTES=str(a.minutes),
        R15_FAST="1", R15_NEXT="0", R15_PPO_EPOCHS="2", R15_PPO_THREADS="1",
        R15_BATCH="1", R15_NATIVE="0", R15_SYSTEM="0", R15_LEARN="0",
        R15_COMPARE="0", R15_CACHE="verify", R15_FIXED="32", RL_INTERVAL="1", RL_DELTA="1",
        EVOLVE_DEFENSE="0", HASTE_BONUS="0", HASTE_EPISODES="0", CHECK_INTERVAL=str(a.control),
        DASHBOARD_MINUTES="0", FINAL="0", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    if a.demos:
        os.environ["R27_DEMOS"] = str(a.demos.resolve())
    import torch
    ck = torch.load(a.source, map_location="cpu", weights_only=True)
    if "trial27" in ck or ck.get("objective")!="paired24" or "r26Origin" not in ck:
        ap.error("Expected an R26 latest.pt")
    common = dict(source=digest(a.source), start=ck["step"]*16, episodes=a.episodes,
                  control=a.control, workers=a.workers, demos=digest(a.demos) if a.demos else None,
                  focus=digest(Path(os.environ["FOCUS_PATH"])) if os.getenv("FOCUS_PATH") else None)
    del ck
    root.mkdir(parents=True, exist_ok=True)
    config = root / "comparison.json"
    if not config.exists():
        with config.open("x") as out:
            json.dump(common, out)
    if json.loads(config.read_text()) != common:
        ap.error("Comparison snapshot or budget changed")
    trial = dict(common,arm=a.arm)
    pin = path / "trial.json"
    if not path.exists():
        path.mkdir()
        shutil.copyfile(a.source, path/"latest.pt")
        pin.write_text(json.dumps(trial))
    if json.loads(pin.read_text()) != trial:
        ap.error("Wrong branch manifest")
    from rl.train import run
    import fcntl
    with (path/".lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()


if __name__ == "__main__":
    main()
