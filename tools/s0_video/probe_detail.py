import json
x,y=16057,12194
print(json.dumps([[(x+i)/512,(y+j)/512] for i in range(-128,129,8) for j in range(-144,-88,2)]))
