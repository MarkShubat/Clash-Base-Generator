"""Build the R25.1 candidate from the pinned R25 release without changing R25."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import hashlib
import sys

BASE = '5b25636cd0737475f794453dfd1cfb8c031c593609df88a49d3df06ff4a00078'


def build(source, dest):
    if hashlib.sha256(source.read_bytes()).hexdigest() != BASE or source.resolve() == dest.resolve():
        raise ValueError('Supply original R25 and a separate destination')
    with ZipFile(source) as z:
        files = {name: z.read(name) for name in z.namelist()}

    def change(name, old, new):
        path = 'trainer/rl/' + name + '.py'
        text = files[path].decode()
        if text.count(old) != 1:
            raise ValueError((name, old))
        files[path] = text.replace(old, new).encode()

    # For the pinned 19.32.4 engine only. No hidden positions in the defense stream.
    change('raid_assets', 'if (type == 63000055) {', '''if (type == 63000035 && ((const unsigned char *)building)[0x171] == 0) {
            sample[used++]=(ClashDefenseState){.id=read_integer(building,0x30), .angle=-3};
            if (used >= 512) break;
        }
        if (type == 63000055) {''')
    # The native second attack sees only surviving buildings.
    change('engine/guards', 'def resume(doc,', """def tesla_threshold(palette, items, remaining):
    scored = [i for i, it in enumerate(items)
              if palette[it['key']]['group'] not in ('trap', 'wall')]
    alive = sum(remaining[i] > 0 for i in scored)
    if not alive or len(scored) > 100:
        raise ValueError('Unsupported Capital building count')
    # First destruction count strictly above half, translated to the
    # engine's ceil-rounded percentage for this wave alone.
    needed = len(scored)//2 + 1 - (len(scored) - alive)
    return max(0, (100 * needed + alive - 1) // alive)


def resume(doc,""")
    change('engine/guards', '    expected = list(slots(items))', """    if any(it['key']=='Mega Tesla' and state['remaining'][i] > 0 for i,it in enumerate(items)):
        doc['teslaThreshold'] = tesla_threshold(catalogue['modes']['capital'], items, state['remaining'])
    expected = list(slots(items))""")
    native = 'trainer/tools/clash-replay/standalone_replay.c'
    body = files[native].decode()
    for old, new in [
        ('struct ClashSession {', 'struct ClashSession {\n    int tesla_threshold;'),
        ('static int restore_ammo(ClashSession *session);',
         'static int update_teslas(ClashSession *, int);\nstatic int restore_ammo(ClashSession *session);'),
        ('&& !restore_ammo(session)', '&& (!restore_ammo(session) || !update_teslas(session,1))'),
        ('if (!restore_guards(session,next))', 'if (!restore_guards(session,next) || !update_teslas(session,0))'),
        ('#include "guards.h"', '#include "guards.h"\n' + Path(__file__).with_name('tesla.h').read_text()),
    ]:
        if body.count(old) != 1:
            raise ValueError(old)
        body = body.replace(old, new)
    files[native] = body.encode()
    cap = 'engine/capital'
    change(cap, 'self.sent, self.spent = [], set()', '''self.sent, self.spent = [], set()
        self.revealed = frozenset()''')
    change(cap, 'self.garrison.consume(v["defenseFrames"])', '''for _, rows in v["defenseFrames"]:
            shown = frozenset(self.placed[r[0]][0] for r in rows
                              if len(r) > 3 and r[3] == -3 and r[0] in self.placed)
            rows[:] = [r for r in rows if len(r) < 4 or r[3] != -3]
            self.revealed = shown
        self.garrison.consume(v["defenseFrames"])''')
    change(cap, '        self.garrison.capture(tick, v)', """        self._first_wave_teslas(v.get('destruction', 0))
        self.garrison.capture(tick, v)""")
    change(cap, '    def observe(self):', """    def _first_wave_teslas(self, percent):
        # Native reveal can lag the public district score by several ticks.
        # A resumed session has a wave-local score and its own cumulative trigger.
        if percent < 51 or self.request.get('remaining') is not None:
            return
        if not hasattr(self, '_public_teslas'):
            self._public_teslas = frozenset(
                i for i,item in enumerate(self.request['board']['items'])
                if item['key'] == 'Mega Tesla')
        self.revealed = self.revealed.union(i for i in self._public_teslas if i in self.hp)

    def observe(self):""")
    change(cap, 'hit = jumps ==', """hit = self.revealed == getattr(self, '_zone_shown', None) and jumps ==""")
    change(cap, '        if hit and result != self._zone:', '''        # A reveal bars the footprint, not a new four-tile margin or flood barrier.
        for i in self.revealed - dead:
            item = board["items"][i]
            d = self.engine.cat["modes"]["capital"][item["key"]]
            result.difference_update((item["x"]+x, item["y"]+y)
                                     for x in range(d["w"]) for y in range(d["h"]))
        if hit and result != self._zone:''')
    change(cap, 'self._cached_jumps = jumps', 'self._zone_shown = self.revealed\n            self._cached_jumps = jumps')
    change(cap, '    def try_drop(self, drop):', """    def _shown_tesla(self, cmd, drop):
        if not self.revealed or self.engine.cards[drop.card][2]:
            return False
        x, y = (cmd['c'][axis]//512 - self.margin for axis in ('x', 'y'))
        for i in self.revealed:
            item = self.request['board']['items'][i]
            if i in self.hp and 0 <= x-item['x'] < 2 and 0 <= y-item['y'] < 2:
                return True
        return False

    def try_drop(self, drop):""")
    change(cap, '        self.trying=True', """        if self._shown_tesla(cmd, drop):
            self._advance(now+1, [])
            self.snapshot['commandApplied'] = [False]
            return None
        self.trying=True""")
    change(cap, '            cmd["c"]["base"]["t"] = now', """            if drop is not None and self._shown_tesla(cmd, drop):
                self.failed = True
                raise RuntimeError('troop on revealed Tesla')
            cmd["c"]["base"]["t"] = now""")
    change('perf', "if not hasattr(b,'_planes'):", """shown = getattr(b, 'revealed', frozenset())
    if not hasattr(b,'_planes') or shown != getattr(b, '_plane_shown', None):
        b._plane_shown = shown""")
    change('perf', "or d.get('hidden'):", "or (d.get('hidden') and i not in shown):")
    change('train', "or d.get('hidden') or i not in b.hp", "or (d.get('hidden') and i not in getattr(b,'revealed',())) or i not in b.hp")
    change('reactive', "and not pal[b.request['board']['items'][i]['key']].get('hidden')",
           "and (i in getattr(b,'revealed',()) or not pal[b.request['board']['items'][i]['key']].get('hidden'))")
    change('reactive', '# Item indices and visibility flags stay fixed throughout this battle.',
           '# Cache only public buildings. Add live reveals at each observation.')
    change('reactive', 'structures=self.visible.intersection(b.hp)\n        if not self.structures.issubset(structures):',
           "structures=self.visible.union(getattr(b,'revealed',())).intersection(b.hp)\n        if self.structures != structures:")
    change('train', 'def image(b,hist):', """def second_preview(b, hist, result):
    # A last-tick kill can cross 50% before the final native reveal sample.
    # Only augment the first-wave terminal observation, never the shared opener.
    from copy import copy
    if result['percent'] >= 51:
        view = copy(b)
        view.revealed = b.revealed.union(
            i for i, item in enumerate(b.request['board']['items'])
            if item['key'] == 'Mega Tesla' and result['remaining'][i] > 0)
        b = view
    preview = image(b, hist)
    preview[12:26] = 0
    return preview


def image(b,hist):""")
    change('train', '                    preview=image(b,hist)\n                    preview[12:26]=0',
           '                    if phase == 0:preview=second_preview(b,hist,result)')
    change('train', 'blocked_zone=None', 'blocked_zone=None\n                    refusals=[]')
    change('train', 'zone_key = (b.hp.keys(), getattr(b, "_jumps", ()))',
           'zone_key = (b.hp.keys(), getattr(b, "_jumps", ()), b.revealed)')
    change('train', "stats['dropRefused']+=1", """stats['dropRefused']+=1
                            if len(refusals)<32:
                                refusals.append(dict(tick=int(now),card=str(card),cell=[int(u),int(y)],
                                    offset=[int(dx),int(dy)],jumps=list(zone_key[1]),shown=sorted(zone_key[2])))""")
    change('train', 'trace.append(dict(recipe=recipe,', 'trace.append(dict(refusals=refusals,recipe=recipe,')
    change('train', "            row['constrained']=rec", """            if rec['reactions'].get('dropRefused'):
                row['refusals']=[w['refusals'] for w in rec['trace']]
                write(slug+'/last_refusal.json',dict(layout=board,seed=rec['seed'],trace=rec['trace'],step=step))
            row['constrained']=rec""")
    files['trainer/rl/tesla_check.py'] = Path(__file__).with_name('tesla_check.py').read_bytes()
    change('guard_check', '        mines(engine)', '''        from rl.tesla_check import verify_teslas
        verify_teslas(engine)
        mines(engine)''')
    files['trainer/tests/rl/test_tesla.py'] = Path(__file__).with_name('test_tesla.py').read_bytes()
    for name, data in files.items():
        if name.endswith('.py'):
            compile(data, name, 'exec')
    with ZipFile(dest, 'w') as z:
        for name, data in sorted(files.items()):
            z.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    print(hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
