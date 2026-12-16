"""Геном базы для коэволюции: случайная валидная расстановка и мутации, включая стены.

Набор объектов района неизменен: меняются только позиции и режимы ловушек. Каждая выданная база прошла
layout.validate и оставляет атакующему не меньше min_deploy_cells клеток высадки (config/coevolution.json).
"""
import functools
import json
from pathlib import Path

import coevo
import layout

CONFIG = Path(__file__).resolve().parents[1] / "config/coevolution.json"


def load(path=CONFIG):
    return json.loads(Path(path).read_text())


@functools.lru_cache(maxsize=None)
def catalog():
    return layout.definitions()


@functools.lru_cache(maxsize=None)
def terrain(district):
    return layout.read_json(layout.ROOT / f"district_topologies/{layout.DISTRICTS[district][0]}_topology.json")["map"]["cells"]


def deploy_cells(district, items):
    """Свободные клетки стартовой зоны при этой расстановке."""
    return len(approx_zone(district, items))


def approx_zone(district, items):
    """Приближение зоны высадки без каталога движка: стартовая полоса минус отступ зданий. Точная - sim/zone.py."""
    cells, red = terrain(district), layout.red_zone(items)
    return {(x, y) for y in range(layout.SIZE) for x in range(layout.SIZE)
            if cells[y][x] == "deployment_zone" and (x, y) not in red}


class Grid:
    """Занятость поля: рельеф и уже поставленные объекты."""

    def __init__(self, district, items):
        self.cells, self.taken, self.items = terrain(district), {}, items
        for i, item in enumerate(items):
            if "x" in item:
                self.put(i, item["x"], item["y"])

    def size(self, i):
        definition = catalog()[self.items[i]["key"]]
        return definition["width"], definition["height"]

    def footprint(self, i, x, y):
        width, height = self.size(i)
        return [(a, b) for a in range(x, x + width) for b in range(y, y + height)]

    def fits(self, i, x, y):
        width, height = self.size(i)
        if not (0 <= x <= layout.SIZE - width and 0 <= y <= layout.SIZE - height):
            return False
        return all(self.cells[b][a] == "grass" and (a, b) not in self.taken for a, b in self.footprint(i, x, y))

    def put(self, i, x, y):
        self.items[i]["x"], self.items[i]["y"] = x, y
        self.taken.update(dict.fromkeys(self.footprint(i, x, y), i))

    def lift(self, i):
        for cell in self.footprint(i, self.items[i]["x"], self.items[i]["y"]):
            del self.taken[cell]


def finish(document, items, district, config):
    """Документ с этой расстановкой, если она валидна и оставляет место для высадки; иначе None."""
    child = coevo.replace_items(document, items)
    if layout.validate(child) or (config["min_deploy_cells"] and
                                  deploy_cells(district, items) < config["min_deploy_cells"]):
        return None
    return child


# --- случайная база ---

def random_base(rng, reference, config, *, free_walls=False):
    """Те же объекты (ключи, уровни), случайные позиции и режимы ловушек; стены отрезками или по одной."""
    district, source, _ = layout.board_of(reference)
    settings = config["random_base"]
    for _ in range(settings["attempts"]):
        items = [{k: v for k, v in item.items() if k not in ("x", "y")} for item in source]
        grid = Grid(district, items)
        walls = [i for i, item in enumerate(items) if item["key"] == "Wall"]
        rest = sorted((i for i in range(len(items)) if i not in set(walls)),
                      key=lambda i: (-(grid.size(i)[0] * grid.size(i)[1]), i))
        if not all(scatter(rng, grid, i) for i in rest):
            continue
        if (all(scatter(rng, grid, i) for i in walls) if free_walls
                else lay_walls(rng, grid, walls, settings)):
            for item in items:
                if item["key"] in layout.MODES:
                    item["mode"] = rng.choice(layout.MODES[item["key"]])
            child = finish(reference, items, district, config)
            if child:
                return child
    return None


def scatter(rng, grid, i):
    for _ in range(300):
        x, y = rng.randint(0, layout.SIZE - 1), rng.randint(0, layout.SIZE - 1)
        if grid.fits(i, x, y):
            grid.put(i, x, y)
            return True
    return False


def lay_walls(rng, grid, walls, settings):
    queue = list(walls)
    while queue:
        for _ in range(300):
            x, y = rng.randint(0, layout.SIZE - 1), rng.randint(0, layout.SIZE - 1)
            if grid.fits(queue[0], x, y):
                break
        else:
            return False
        step = rng.choice(((1, 0), (0, 1)))
        for _ in range(min(rng.randint(settings["wall_min"], settings["wall_max"]), len(queue))):
            if not grid.fits(queue[0], x, y):
                break
            grid.put(queue.pop(0), x, y)
            x, y = x + step[0], y + step[1]
    return True


# --- мутации ---

def wall_run(grid, i):
    """Прямой отрезок стен через стену i: (индексы, ось) - самый длинный из двух."""
    best = ([i], (1, 0))
    for axis in ((1, 0), (0, 1)):
        run = [i]
        for sign in (-1, 1):
            x, y = grid.items[i]["x"], grid.items[i]["y"]
            step = 1
            while True:
                cell = (x + sign * axis[0] * step, y + sign * axis[1] * step)
                j = grid.taken.get(cell)
                if j is None or grid.items[j]["key"] != "Wall":
                    break
                run.append(j)
                step += 1
        if len(run) > len(best[0]):
            best = (run, axis)
    return best


def shift(grid, indices, dx, dy):
    """Сдвигает объекты вместе; при неудаче возвращает всё как было."""
    old = [(i, grid.items[i]["x"], grid.items[i]["y"]) for i in indices]
    for i in indices:
        grid.lift(i)
    if all(grid.fits(i, x + dx, y + dy) for i, x, y in old) and len({(x + dx, y + dy) for _, x, y in old}) == len(old):
        for i, x, y in old:
            grid.put(i, x + dx, y + dy)
        return True
    for i, x, y in old:
        grid.put(i, x, y)
    return False


def transplant(grid, positions, radius=6):
    """Place a fragment, repacking displaced neighbors locally. Roll back on failure."""
    moving = set(positions)
    for i, xy in positions.items():
        moving.update(grid.taken[c] for c in grid.footprint(i, *xy) if c in grid.taken)
    old = {i: (grid.items[i]["x"], grid.items[i]["y"]) for i in sorted(moving)}
    for i in old:
        grid.lift(i)
    placed = []
    def place(i, xy):
        if not grid.fits(i, *xy):
            return False
        grid.put(i, *xy)
        placed.append(i)
        return True

    if all(place(i, xy) for i, xy in positions.items()):
        neighbors = sorted((i for i in old if i not in positions),
                           key=lambda i: -len(grid.footprint(i, 0, 0)))
        for i in neighbors:
            x, y = old[i]
            if not any(place(i, (x+a, y+b)) for r in range(1, radius+1)
                       for a in range(-r, r+1) for b in range(-r, r+1)
                       if max(abs(a), abs(b)) == r):
                break
        else:
            return True
    for i in placed:
        grid.lift(i)
    for i, xy in old.items():
        grid.put(i, *xy)
    return False


def mutate(rng, document, radius, changes, config):
    """Валидная соседняя база с тем же набором объектов или None. Стены двигаются наравне со зданиями."""
    district, source, _ = layout.board_of(document)
    weights = config["base_mutation"]["weights"]
    for _ in range(config["base_mutation"]["tries"]):
        items = [dict(item) for item in source]
        grid = Grid(district, items)
        walls = [i for i, item in enumerate(items) if item["key"] == "Wall"]
        solid = [i for i in range(len(items)) if i not in walls and catalog()[items[i]["key"]]["kind"] != "trap"]
        traps = [i for i, obj in enumerate(items) if catalog()[obj["key"]]["kind"] == "trap"]
        switchable = [i for i in traps if items[i]["key"] in layout.MODES]
        for _ in range(rng.randint(1, changes)):
            op = rng.choices(list(weights), list(weights.values()))[0]
            dx, dy = rng.randint(-radius, radius), rng.randint(-radius, radius)
            if op == "cluster" and solid:
                anchor = items[rng.choice(solid)]
                span = rng.randint(3, 7)
                cluster = [i for i, obj in enumerate(items)
                           if max(abs(obj[k] - anchor[k]) for k in ("x", "y")) <= span]
                if len(cluster) > 1:
                    transplant(grid, {i: (items[i]["x"]+dx, items[i]["y"]+dy) for i in cluster})
            elif op == "wall_move" and walls:
                shift(grid, [rng.choice(walls)], dx, dy)
            elif op == "wall_segment" and walls:
                run, axis = wall_run(grid, rng.choice(walls))
                along = rng.randint(-radius, radius) if rng.random() < 0.5 else 0
                across = rng.choice((-1, 1)) * rng.randint(1, radius)
                shift(grid, run, axis[0] * along + axis[1] * across, axis[1] * along + axis[0] * across)
            elif op in ("move", "far") and solid + traps:
                i = rng.choice(solid + traps)
                if op == "far":
                    dx, dy = rng.randint(0, layout.SIZE - 1) - items[i]["x"], rng.randint(0, layout.SIZE - 1) - items[i]["y"]
                shift(grid, [i], dx, dy)
            elif op == "swap" and solid:
                i = rng.choice(solid)
                peers = [j for j in solid if items[j]["key"] != items[i]["key"]]
                if peers:
                    j = rng.choice(peers)
                    (xi, yi), (xj, yj) = (items[i]["x"], items[i]["y"]), (items[j]["x"], items[j]["y"])
                    transplant(grid, {i: (xj, yj), j: (xi, yi)})
            elif op == "mode" and switchable:
                i = rng.choice(switchable)
                items[i]["mode"] = rng.choice([m for m in layout.MODES[items[i]["key"]] if m != items[i].get("mode")])
        if items != source:
            child = finish(document, items, district, config)
            if child:
                return child
    return None


def crossover(rng, parent, donor, config):
    """Copy a spatial cluster from a compatible parent, retaining object identities."""
    district, source, _ = layout.board_of(parent)
    other, target, _ = layout.board_of(donor)
    if district != other or len(source) != len(target):
        return None
    def identity(o):
        return o["key"], o["level"]
    def location(o):
        return o["x"], o["y"]
    # Match shared cells first, including when the donor reordered duplicate objects.
    available = {}
    for i, obj in enumerate(source):
        available.setdefault(identity(obj), {})[location(obj)] = i
    aligned = [None] * len(source)
    remaining = []
    for obj in target:
        pool = available.get(identity(obj), {})
        if location(obj) in pool:
            aligned[pool.pop(location(obj))] = obj
        else:
            remaining.append(obj)
    for obj in remaining:
        pool = available.get(identity(obj))
        if not pool:
            return None
        aligned[pool.popitem()[1]] = obj
    changed = [b for a, b in zip(source, aligned)
               if location(a) != location(b) or a.get("mode") != b.get("mode")]
    if not changed:
        return None
    for _ in range(config["base_mutation"]["tries"]):
        anchor = rng.choice(changed)
        radius = rng.randint(3, 8)
        region = {i: location(obj) for i, obj in enumerate(aligned)
                  if max(abs(obj[k] - anchor[k]) for k in ("x", "y")) <= radius}
        items = [dict(item) for item in source]
        if not transplant(Grid(district, items), region):
            continue
        for i in region:
            if "mode" in aligned[i]:
                items[i]["mode"] = aligned[i]["mode"]
            else:
                items[i].pop("mode", None)
        child = finish(parent, items, district, config)
        if child:
            return child
    return None
