"""Optional R15 fast paths. No parameters or persistent model buffers."""
import os
import time
import threading
import queue
from concurrent.futures import Future
from collections import Counter
from contextlib import contextmanager

import torch
from torch.distributions import Categorical

FAST = os.getenv('R15_FAST') == '1'
NEXT = FAST and os.getenv('R15_NEXT') == '1'
FIXED = int(os.getenv('R15_FIXED', '32' if FAST else '8'))
PPO_THREADS = int(os.getenv('R15_PPO_THREADS', '1'))
EPOCHS = int(os.getenv('R15_PPO_EPOCHS', '3'))
if EPOCHS not in (2,3):
    raise ValueError('R15_PPO_EPOCHS must be 2 or 3')
if FIXED < 1 or PPO_THREADS < 1:
    raise ValueError('invalid perf settings')


class Profile:
    def __init__(self):
        self.lock = threading.Lock()
        self.seconds = Counter()
        self.local = threading.local()

    @contextmanager
    def measure(self, name):
        key = getattr(self.local, 'prefix', '') + name
        start = time.perf_counter()
        try:
            yield
        finally:
            elapsed = time.perf_counter() - start
            with self.lock:
                self.seconds[key] += elapsed

    def snapshot(self):
        with self.lock:
            return {k:round(v,4) for k,v in self.seconds.items()}


def encode(net, x):
    if NEXT and x.device.type=="cpu":
        x=x.contiguous(memory_format=torch.channels_last)
    m = net.map(x[:,:10])+net.extra(x[:,10:14])+net.cues(x[:,14:])
    z = net.att(torch.nn.functional.avg_pool2d(m,5).flatten(2).transpose(1,2))
    return m,z.flatten(1)


def selected_xy(net, m, y, cards):
    # PixelShuffle(2) consumes four adjacent channels per card.
    hidden = net.xy[:2](m + net.bias(y)[:,:,None,None])
    layer = net.xy[2]
    w = layer.weight.view(net.n,4,32)[cards]
    b = layer.bias.view(net.n,4)[cards]
    out = torch.bmm(w,hidden.flatten(2)) + b[:,:,None]
    return net.xy[3](out.view(-1,4,25,25)).flatten(1)


def compact(net,x,f,legal,spell,a,lengths,inverse,aux):
    # Share only identical army previews within this optimizer step.
    m,z = encode(net,x)
    z = z[inverse]
    z = (net.inp(torch.cat([z,f[:,12:]],1))+net.rule(f[:,:3])+net.context(f[:,3:12])).tanh()
    padded = torch.nn.utils.rnn.pad_sequence(z.split(lengths),batch_first=True)
    y = net.mem(padded)[0]
    y = torch.cat([r[:n] for r,n in zip(y,lengths)])
    if aux:
        return None,torch.nn.functional.linear(y,net.head.weight[-4:],net.head.bias[-4:]),None
    card,dx,dy,wait,v = net.head(y).split([net.n,512,512,665,4],1)
    build = f[:,-1]>0
    active = ~build
    deploy = active & (a[:,5]==0)
    def dist(logits):
        return Categorical(logits=logits,validate_args=False)
    cp = dist(card.masked_fill(~legal[:,:net.n],-1e8))
    gate = dist(torch.cat([torch.zeros_like(card[:,:1]),net.pause(y).masked_fill(~legal[:,net.n:],-1e8)],1))
    drop = 1-a[:,5].float()
    lp = gate.log_prob(a[:,5])+drop*cp.log_prob(a[:,0])
    ch,gh = cp.entropy(),gate.entropy()
    ent = gh+drop*ch
    wh = torch.zeros_like(lp)
    ph = torch.zeros_like(lp)
    if active.any():
        wp = dist(wait[active]-torch.log1p(torch.arange(665,device=x.device)/10))
        lp[active] += wp.log_prob(a[active,4])
        wh[active] = wp.entropy()
    if deploy.any():
        idx = inverse[deploy]
        c = a[deploy,0]
        loc = selected_xy(net,m[idx],y[deploy],c)
        pp = dist(loc.masked_fill(~(x[idx,0].flatten(1).bool()|spell[c,None]),-1e8))
        other = dist(torch.stack([dx[deploy],dy[deploy]]))
        lp[deploy] += pp.log_prob(a[deploy,1])+other.log_prob(a[deploy,2:4].T).sum(0)
        ph[deploy] = pp.entropy()
    net.diag = tuple(t.detach() for t in (ch,ph,wh,gh,build))
    return lp,v,ent+ph+wh


@torch.no_grad()
def recruit(net,z,f,legal,h):
    z = (net.inp(torch.cat([z,f[:,12:]],1))+net.rule(f[:,:3])+net.context(f[:,3:12])).tanh()
    y,h = net.mem(z[:,None],h)
    logits = torch.nn.functional.linear(y[:,0],net.head.weight[:net.n],net.head.bias[:net.n])
    cp = Categorical(logits=logits.masked_fill(~legal[:,:net.n],-1e8),validate_args=False)
    c = cp.sample()
    a = torch.zeros((len(c),6),device=c.device,dtype=torch.long)
    a[:,0] = c
    return a,cp.log_prob(c),h


class Decisions:
    """Group independent deployment requests, never cross an optimizer step."""
    def __init__(self,net,spell,limit):
        self.net,self.spell,self.limit = net,spell,limit
        self.q = queue.Queue()
        self.thread = threading.Thread(target=self.loop,daemon=True)
        self.thread.start()

    def choose(self,*args):
        result = Future()
        self.q.put((result,args))
        return result.result()

    @torch.no_grad()
    def loop(self):
        while True:
            first = self.q.get()
            if first is None:
                return
            batch = [first]
            deadline = time.perf_counter()+.0005
            while len(batch)<self.limit:
                try:
                    batch.append(self.q.get(timeout=max(0,deadline-time.perf_counter())))
                except queue.Empty:
                    break
            try:
                xs,fs,ls,hs = zip(*(args for _,args in batch))
                a,p,_,h,_ = self.net(torch.cat(xs),torch.cat(fs),torch.cat(ls),
                                     self.spell,torch.cat(hs,1),batch=len(batch),quick=True)
                a,p = a.cpu(),p.cpu()
                for i,(future,_) in enumerate(batch):
                    future.set_result((a[i:i+1],p[i:i+1],h[:,i:i+1].contiguous()))
            except Exception as exc:
                for future,_ in batch:
                    if not future.done():
                        future.set_exception(exc)

    def close(self):
        self.q.put(None)
        self.thread.join()


def terrain(b):
    # A live session owns its scratch planes. No shared arrays enter PPO.
    import math
    import zlib
    import numpy as np
    cells=b.reachable()
    if not hasattr(b,'_planes'):
        spans={}
        palette=b.engine.cat['modes']['capital']
        for i,item in enumerate(b.request['board']['items']):
            d=palette[item['key']]
            if d['group']=='trap' or d.get('hidden'):
                continue
            u,v=item['x'],item['y']
            spans[i]=(slice(v,v+d['h']),slice(u,u+d['w']),
                      {'wall':1,'hall':2}.get(d['group'],3),
                      item.get('level',1)/10,(zlib.crc32(item['key'].encode())%997)/997)
        b._planes=np.zeros((7,50,50),np.float32)
        b._spans=spans
        b._last_hp={}
        b._cells=None
    planes=b._planes
    if cells is not b._cells:
        planes[0].fill(0)
        if cells:
            u,v=zip(*cells)
            planes[0,v,u]=1
        b._cells=cells
    for i in b._last_hp.keys()-b.hp.keys():
        if i in b._spans:
            y,x,*_=b._spans[i]
            planes[1:,y,x]=0
    for i,hp in b.hp.items():
        if hp==b._last_hp.get(i) or i not in b._spans:
            continue
        y,x,k,level,code=b._spans[i]
        if i not in b._last_hp:
            planes[k,y,x]=1
            planes[5,y,x]=level
            planes[6,y,x]=code
        planes[4,y,x]=math.log1p(hp)/16
    b._last_hp=b.hp.copy()
    out=np.zeros((27,50,50),np.float32)
    out[:5]=planes[:5]
    out[10:12]=planes[5:]
    return out


def probe_batches(path, active):
    count = int(os.getenv('R15_PROBE_BATCHES', '0'))
    if os.getenv('R15_STABLE')=='1':
        if count or EPOCHS!=2 or path.name!='R15_multi_v1' or not (path/'latest.pt').is_file():
            raise ValueError('R15.3 requires the existing production checkpoint and two passes')
        return 0
    if count or EPOCHS != 3:
        if path.name != 'R15_bench' or not (path/'latest.pt').is_file():
            raise ValueError('PPO experiment requires a copied R15_bench checkpoint')
        if count < len(active) or count % len(active):
            raise ValueError('use complete district cycles')
    return count
