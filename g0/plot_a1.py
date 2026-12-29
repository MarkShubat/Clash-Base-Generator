"""Plot a pair of static ground coverage maps for a single board."""
import sys
from pathlib import Path
import json
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Patch
from scipy import ndimage as nd
from coverage_a1 import maps, t, HEAVY


def plot(board, target):
    slug = {v:k for k,v in t.IDS.items()}[board['board']['id']]
    l, sources = maps(board, slug)
    free = l['walk'] & ~l['walls'] & ~l['built']
    field = l['ground_splash']
    colors = ['#ff6147','#ffc961','#3fbcab','#137787']
    fig, axes = plt.subplots(1,2,figsize=(13,8), facecolor='#101822')
    fig.subplots_adjust(left=.047,right=.97,top=.83,bottom=.135,wspace=.115)
    fig.text(.044,.935,slug.replace('_',' ').title()+'   /   '+t.ident(board)[:12],
             color='white',size=20,weight='bold')
    fig.text(.045,.891,'Наземный сплэш   •   Свободные клетки на расстоянии до 2 клеток от застройки',
             color='#b9cadb',size=13)
    for ax, key, name in zip(axes,['built','defense'],['Все здания','Только огневые сооружения']):
        m = free & (nd.distance_transform_edt(~l[key]) <= 2)
        ax.set_facecolor('#101822')
        ax.set(xlim=(0,50),ylim=(50,0),aspect='equal',xticks=range(0,51,5),yticks=range(0,51,5))
        ax.tick_params(colors='#bcccdc',length=0,pad=5)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_title(f'{name}   •   без огня по площади {int((m & (field==0)).sum())} / {m.sum()}',
                     color='white',size=12,pad=12,loc='left')
        from matplotlib.colors import ListedColormap
        img = np.where(l['walk'],1,0)
        img[l['start']] = 2
        img[l['walls']] = 3
        img[m] = 4+np.minimum(3,field[m]).astype(int)
        ax.imshow(img,cmap=ListedColormap(['#101822','#233447','#364b61','#879ab1']+colors),
                  extent=(0,50,50,0),interpolation='nearest',vmin=0,vmax=7)
        for i in t.items(board):
            k = i['key']
            if k == 'Wall' or t.CAT[k]['kind']=='trap':
                continue
            x,y = t.pos(i)
            w,h = t.size(i)
            ax.add_patch(Rectangle((x+.05,y+.05),w-.1,h-.1,fc='#495975' if l['defense'][y,x] else '#233447',
                                   ec='white' if k in HEAVY else '#70849c',lw=1.4 if k in HEAVY else .6))
            label = {'Blast Bow':'Л','Rocket Artillery':'Р','Crusher':'Д','Multi Mortar':'М','District Hall':'ТХ','Bomb Tower':'Б'}.get(k)
            if label:
                ax.text(x+w/2,y+h/2,label,color='white',ha='center',va='center',size=10,weight='bold')
        ax.grid(color='white',alpha=.10,lw=.55)
    fig.legend([Patch(color=c) for c in colors],['Нет покрытия','1 источник','2 источника','3 и более'],
               ncol=4,loc='lower center',bbox_to_anchor=(.5,.056),frameon=False,labelcolor='white',fontsize=12)
    fig.text(.5,.028,'Л — большой лук     Р — ракета     М — мультимортира     Д — дробилка     Б — башня бомбёра     •     Без ловушек и движения войск',
             color='#b9cadb',size=10,ha='center')
    fig.savefig(target,dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    plot(json.loads(Path(sys.argv[1]).read_bytes()),sys.argv[2])
