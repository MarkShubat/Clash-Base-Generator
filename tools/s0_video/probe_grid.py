import json
x,y=16057,12194
pts={(x,y)}
pts.update((x+dx,y+dy) for dx in range(-240,241,16) for dy in range(-240,49,16))
pts.update((x,y+i) for i in range(-250,1))
pts.update((x+i,y) for i in range(-512,513,8))
print(json.dumps([(u/512,v/512) for u,v in sorted(pts)]))
