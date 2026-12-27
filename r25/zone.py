"""Capital deployment flood fill. Jump opens transit only."""


import json

NEIGHBOURS = ((-1, 0), (1, 0), (0, -1), (0, 1),
              (-1, -1), (-1, 1), (1, -1), (1, 1))


def with_deploy_areas(catalogue, database):
    """Read continuation rows once per engine. Keep the viewer catalogue intact."""
    areas = {}
    for path in (database / "capital_districts").glob("*.json"):
        data = json.loads(path.read_bytes())
        name = data["identity"]["name"]
        rects = []
        for row in data["rows"]:
            fields = row["raw_fields"]
            values = [fields.get("DeployArea" + key) for key in ("X", "Y", "Width", "Height")]
            if all(v in (None, "") for v in values):
                continue
            if any(v in (None, "") for v in values):
                raise ValueError(f"Incomplete deployment area for {name}")
            rect = tuple(map(int, values))
            if min(rect[2:]) <= 0:
                raise ValueError(f"Invalid deployment area for {name}")
            rects.append(rect)
        if not rects or tuple(catalogue["deployAreas"][name]) != rects[0]:
            raise ValueError(f"Deployment catalogue mismatch for {name}")
        areas[name] = tuple(rects)
    if areas.keys() != catalogue["deployAreas"].keys():
        raise ValueError("Incomplete deployment catalogue")
    return dict(catalogue, deployRects=areas)


def reachable(catalogue, board, dead=frozenset(), jumps=()):
    """Клетки (x, y), куда можно высаживаться. dead - номера разрушенных объектов board["items"]."""
    palette = catalogue["modes"]["capital"]
    blocked, bridges = set(), set()

    def covered(i, j):
        return any((512*i+256-x)**2 + (512*j+256-y)**2 < r*r for x,y,r in jumps)

    for obstacle in board["obstacles"]:
        art = catalogue["terrainArt"][obstacle["type"]]
        if not art["passable"]:
            cells = {(obstacle["x"] + i, obstacle["y"] + j) for i in range(art["w"]) for j in range(art["h"])}
            blocked.update(cells)
            if jumps and art.get("jumpable"):
                bridges.update(cells)
    if jumps:
        blocked = blocked - {c for c in bridges if covered(*c)}
    closed, occupied = set(), set()
    margin = catalogue.get("deployMargin", 4)
    for index, item in enumerate(board["items"]):
        definition = palette[item["key"]]
        if index in dead or definition["group"] == "trap" or definition.get("hidden"):
            continue
        x, y, w, h = item["x"], item["y"], definition["w"], definition["h"]
        occupied |= {(i, j) for i in range(x, x + w) for j in range(y, y + h)}
        if jumps and definition["group"] == "wall":
            closed.update((i,j) for i in range(x,x+w) for j in range(y,y+h) if not covered(i,j))
            continue
        pad = 0 if definition["group"] == "wall" else margin
        closed |= {(i, j) for i in range(x - pad, x + w + pad) for j in range(y - pad, y + h + pad)}
    district = board["id"]
    rects = (catalogue["deployRects"][district] if "deployRects" in catalogue
             else (catalogue["deployAreas"][district],))
    # Only the actual starting cells may bypass building margins.
    seen = {(i, j) for x, y, w, h in rects
            for i in range(max(0, x), min(50, x + w))
            for j in range(max(0, y), min(50, y + h))
            if (i, j) not in blocked and (i, j) not in occupied}
    queue = list(seen)
    for i, j in queue:
        for dx, dy in NEIGHBOURS:
            cell = (i + dx, j + dy)
            if 0 <= cell[0] < 50 and 0 <= cell[1] < 50 and cell not in seen \
                    and cell not in blocked and cell not in closed:
                seen.add(cell)
                queue.append(cell)
    return seen - occupied - bridges

