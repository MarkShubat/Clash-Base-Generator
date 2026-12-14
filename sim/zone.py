"""Зона высадки Столицы на заданном тике: перенос districtZone из clash-battle-engine
(tools/village-viewer/web/village-terrain.js).

Заливка от стартовой полосы района; её останавливают непроходимый рельеф, стены и отступ вокруг зданий.
Это модель интерфейса автора, а не проверка libg.so: ею только упорядочиваются кандидаты и объясняются
отказы, решает всегда бой. Заклинание Jump не учитывается.
"""


def reachable(catalogue, board, dead=frozenset()):
    """Клетки (x, y), куда можно высаживаться. dead - номера разрушенных объектов board["items"]."""
    palette = catalogue["modes"]["capital"]
    blocked = set()
    for obstacle in board["obstacles"]:
        art = catalogue["terrainArt"][obstacle["type"]]
        if not art["passable"]:
            blocked |= {(obstacle["x"] + i, obstacle["y"] + j) for i in range(art["w"]) for j in range(art["h"])}
    closed, occupied = set(), set()
    margin = catalogue.get("deployMargin", 4)
    for index, item in enumerate(board["items"]):
        definition = palette[item["key"]]
        if index in dead or definition["group"] == "trap" or definition.get("hidden"):
            continue
        x, y, w, h = item["x"], item["y"], definition["w"], definition["h"]
        occupied |= {(i, j) for i in range(x, x + w) for j in range(y, y + h)}
        pad = 0 if definition["group"] == "wall" else margin
        closed |= {(i, j) for i in range(x - pad, x + w + pad) for j in range(y - pad, y + h + pad)}
    x, y, w, h = catalogue["deployAreas"][board["id"]]
    # стартовая полоса открыта и внутри отступа
    queue = [(i, j) for i in range(x, min(50, x + w)) for j in range(y, min(50, y + h))
             if (i, j) not in blocked and (i, j) not in occupied]
    seen = set(queue)
    for i, j in queue:
        for cell in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)):
            if 0 <= cell[0] < 50 and 0 <= cell[1] < 50 and cell not in seen \
                    and cell not in blocked and cell not in closed:
                seen.add(cell)
                queue.append(cell)
    return seen - occupied
