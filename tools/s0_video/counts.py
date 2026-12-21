import subprocess,sys,numpy as np
raw=subprocess.check_output(['ffmpeg','-loglevel','error','-i',sys.argv[1],'-vf','fps=30,crop=324:16:142:418,format=gray','-f','rawvideo','-'])
a=np.frombuffer(raw,np.uint8).reshape(-1,16,324).astype(float)
for k,(name,anchors) in enumerate(zip(['Sparky','Barrel','Barbarian','Ram','PEKKA','Miner','Haste','Jump','Lightning'],[[0,3],[0,1,6,50,90],[0,6,53,95],[0,20,90],[0,65],[0,54],[],[0,5,8],[0,50,130]])):
 x=8+35*k
 b=a[:,1:13,x:x+14]
 for l,r in zip(anchors,anchors[1:]):
  z=b[l*30:r*30]
  d=np.abs(z-z[0]).mean((1,2))-np.abs(z-z[-1]).mean((1,2))
  print(name,round(l+int(np.argmin(np.cumsum(d)) + 1)/30,3))
