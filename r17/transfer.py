from collections import OrderedDict
class Transfer:
    """Bounded rehearsal of verified human raids, never part of PPO."""
    def __init__(self):
        self.pool=OrderedDict()
        self.count=self.special=self.accepted=0

    def add(self,key,r,rows):
        if (r.get('source')!='human' or r.get('verified') is not True
            or r.get('default',True) or r['score'][0]!=3 or r.get('rejected',0)
            or r['style'] not in ('policy','sparky','golem','air','inferno','freeze','haste','carts','nopekka')):
            return
        demo=[]
        for row in rows:
            mask=row[5] if len(row)>5 else row[2]
            if len(mask)!=len(row[2]) or any(a and not b for a,b in zip(row[2],mask)):
                return
            demo.append((*row[:2],mask,*row[3:5]))
        if not demo or len(demo)>1200:return
        key=(*key,r['style'])
        self.pool[key]=(demo,8)
        self.pool.move_to_end(key)
        self.accepted+=1
        while len(self.pool)>12 or sum(len(x[0]) for x in self.pool.values())>1200:
            self.pool.popitem(last=False)

    def take(self):
        if not self.pool:return None
        key,(rows,n)=self.pool.popitem(last=False)
        if n>1:self.pool[key]=(rows,n-1)
        self.count+=1
        self.special+=int(key[-1]!='policy')
        return rows
