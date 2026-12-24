import torch,numpy as np, random, time,copy
from rl import train,perf
torch.set_num_threads(1)
torch.manual_seed(1)
net=train.Policy(20)
sp=torch.zeros(20,dtype=torch.bool)
data=[]
for n in [12,18,24,30]:
 rows=[]
 h=None
 for i in range(n):
  if i==0 or i>=n//2:x=torch.rand(27,50,50).half()
  f=torch.rand(37);f[-1]=int(i<n//2)
  m=torch.ones(21,dtype=torch.bool);m[-1]=f[-1]==0
  with torch.no_grad():a,p,_,h,_=net(x[None].float(),f[None],m[None],sp,h)
  rows.append((x.numpy() if i==0 or i>=n//2 else rows[0][0],f.numpy(),m.numpy(),a[0].numpy(),p.item()))
 data.append((None,rows,0))
for fast in [False,True,True,False]:
 perf.FAST=fast
 model=copy.deepcopy(net)
 opt=torch.optim.Adam(model.parameters(),lr=.00015)
 random.seed(9)
 t=time.perf_counter()
 diag=train.learn(model,opt,data,sp,[],[.5,-.5,.2,-.2])
 print(fast,time.perf_counter()-t,diag['loss'],diag['grad'],flush=True)
