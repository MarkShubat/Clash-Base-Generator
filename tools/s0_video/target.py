"""Run S0 against the original board. All times in output are simulation seconds."""
import argparse, json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from skeleton_s0 import parse, layout
from rl.engine import CapitalEngine, Drop

# Video PTS rounded to E2 ticks. Haste was already active at frame 0.
TIMES = [0,5,32,38,61,84,113,292,835,874,941,1009,1169,1651,1670,1784,2526]
WATCH = [41,43,48,49,51,56,57,1,136,137,59,187,2]
def test(engine, seed, mode, stop, stride):
    doc = json.loads((HERE/'v2.json').read_text())
    cmds = doc['trace'][0]['commands']
    if mode == 'video':
        # v2 has the last barbarian before the second ram.
        cmds[14],cmds[15] = cmds[15],cmds[14]
        for cmd, tick in zip(cmds, TIMES, strict=True):
            cmd[0] = tick
    if mode == 'gap':
        cmds[3][0] = cmds[2][0]+6
    board, recipe = parse(doc)
    errors = layout.validate(board)
    if errors:
        raise ValueError(errors)
    with engine.session(board,recipe,seed) as b:
        b.worker.delta = True
        limit = min(int(stop*62.5), b.end)
        def sample():
            t = round(b.tick*.016,3)
            actor = next((a for a in b.snapshot['actorFrame'][1] if a[1]==76000032),None)
            if actor and 41<t<58:
                v=next(a for a in b.snapshot["actorVisualFrame"][1] if a[0]==actor[0])
                print(seed,t,round(actor[2]/512-b.margin,3),round(actor[3]/512-b.margin,3),actor[4]/100,v[5],b.placed.get(v[5],[-1])[0],int(55 in b.spent),sep=",")
        def advance(target):
            while not b.done and b.tick<target:
                b.step(min(target,b.tick+stride),borrow=True)
                sample()
        for i,a in enumerate(recipe['orders'],1):
            tick = engine.serve.native_trial.native_tick(a['at'])
            if tick>=limit: break
            advance(tick)
            if b.done: break
            if b.try_drop(Drop(a['card'],a['x'],a['y'])) is None:
                print("Rejected",i,a['card'],file=sys.stderr)
        advance(limit)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--mode',choices=['video','v2','gap'],default='video')
    p.add_argument('--seed',type=int,default=300038)
    p.add_argument('--count',type=int,default=1)
    p.add_argument('--stop',type=float,default=58)
    p.add_argument('--stride',type=int,default=1)
    a=p.parse_args()
    if min(a.stride,a.count,a.stop)<=0: p.error('Positive stride, count and stop required')
    print("seed,t,x,y,hp,target_id,item,log55_spent")
    repo=Path(os.environ['ENGINE'])
    sys.path.extend(str(repo/'tools'/d) for d in ['village-viewer','clash-replay'])
    import two_attacks as t
    import serve
    from composition_library import local_catalogues
    from linux_runtime import local_worker_command
    library=local_catalogues(t.attack.NoPortraits())['capital']
    t.attack.allow_fractions(serve.native_trial)
    worker=[os.environ['S0_WORKER']] if 'S0_WORKER' in os.environ else local_worker_command()
    with serve.ReplayPool(1,worker_command=worker) as pool:
        engine=CapitalEngine(serve,pool,library,interval=True)
        for seed in range(a.seed,a.seed+a.count):
            test(engine,seed,a.mode,a.stop,a.stride)

if __name__=='__main__':
    main()
