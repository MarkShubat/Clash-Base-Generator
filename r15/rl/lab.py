"""Optional CPU experiment. No checkpoint format changes."""
from collections import OrderedDict
from contextlib import contextmanager
import multiprocessing as mp
import os
import random
import torch

SYSTEM=os.getenv('R15_SYSTEM')=='1'
LEARN=os.getenv('R15_LEARN')=='1'


def advantages(values, outcome, lam=.985):
    """Terminal-only GAE with gamma=1. Keep both attacks in one trajectory."""
    out=[]
    following=outcome
    acc=0.
    for value in reversed(values):
        acc=following-value+lam*acc
        out.append(acc)
        following=value
    return out[::-1]


def frontier(train, original, histories, mode, turn):
    # Keep three complete passes out of four untouched. Use only policy outcomes.
    if turn%4!=0:return original
    def score(bid):
        recent=histories.get('/'.join((bid,mode,'policy')),[])[-64:]
        if len(recent)<8:return -1
        return -abs((sum(recent)+1)/(len(recent)+2)-.30)
    choices=[bid for bid in sorted(train) if score(bid)>-1]
    if len(choices)<2 or len({score(k) for k in choices})==1:return original
    return max(choices,key=score)


class Memory:
    def __init__(self):
        self.rows=OrderedDict()
        self.count=0

    def add(self,key,record,rows):
        if record.get('verified') is not True or record['style']!='policy' or record['score'][0]!=3:return
        # A shorter successful execution replaces a longer one on the same task.
        if key in self.rows and len(self.rows[key])<=len(rows):return
        self.rows[key]=rows
        self.rows.move_to_end(key)
        while len(self.rows)>12 or sum(map(len,self.rows.values()))>1200:
            self.rows.popitem(last=False)

    def take(self):
        if not self.rows:return None
        rows=next(iter(self.rows.values()))
        self.rows.move_to_end(next(iter(self.rows)))
        self.count+=1
        return rows


def serve(pipe,net,play,select,previews,engine):
    pipe.send('ready')
    while True:
        message=pipe.recv()
        if message is None:return
        slug,weights,tasks,cache=message
        select(slug)
        engine.zone_cache=cache
        previews.clear()
        net.load_state_dict({k:torch.from_numpy(v) for k,v in weights.items()})
        for i,job in tasks:
            torch.manual_seed(job[0])
            pipe.send((i,play(job)))


def child(pipe):
    from rl.train import run
    try:run(pipe)
    finally:pipe.close()


class Processes:
    def __init__(self):
        self.pairs=[]
        self.failed=False
        self.batches=0

    def close(self):
        for proc,pipe in self.pairs:
            try:pipe.send(None)
            except OSError:pass
            pipe.close()
        for proc,_ in self.pairs:
            proc.join(8)
            if proc.is_alive():proc.terminate();proc.join(3)
            if proc.is_alive():proc.kill();proc.join()
        self.pairs.clear()

    def collect(self,net,slug,jobs,cache,workers):
        if not self.pairs:
            ctx=mp.get_context('spawn')
            for _ in range(min(2,workers)):
                parent,remote=ctx.Pipe()
                proc=ctx.Process(target=child,args=(remote,))
                proc.start()
                remote.close()
                self.pairs.append((proc,parent))
            for _,pipe in self.pairs:
                if not pipe.poll(150) or pipe.recv()!='ready':raise TimeoutError('worker init')
        weights={k:v.numpy() for k,v in net.state_dict().items()}
        tasks=list(enumerate(jobs))
        for j,(_,pipe) in enumerate(self.pairs):
            pipe.send((slug,weights,tasks[j::len(self.pairs)],cache))
        out=[]
        for i in range(len(jobs)):
            pipe=self.pairs[i%len(self.pairs)][1]
            if not pipe.poll(180):raise TimeoutError('rollout')
            index,result=pipe.recv()
            if i!=index:raise RuntimeError('out of order')
            out.append(result)
        self.batches+=1
        return out


@contextmanager
def processes():
    group=Processes()
    try:yield group
    finally:group.close()
