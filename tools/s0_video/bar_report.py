"""Read stride=1 scans. No kill attribution is inferred from simultaneous hits."""
import sys,json,math
for r in map(json.loads,sys.stdin):
    samples={pt[0]:pt[1:] for pt in r['changes']}
    print('bar',r['bar'],'seed',r['seed'],'rejected',r['rejected'])
    for j,h,p,t,sp,bar,x,y in r['events']:
        if j in (41,43,48) and (p==0 or h-p>=1200):
            later=samples.get(t+20)
            dist=round(math.hypot(x-later[2],y-later[3]),3) if later else None
            print(j,round(t*.016,3),h,p,'targets',sp,bar,'xy',x,y,'distance_320ms',dist)
    for index in (48,49,51,56):
        group=[pt for pt in r['changes'] if pt[1]==index]
        if group:
            print('first/last',index,group[0],group[-1])
