"""Assign settlement symbols to distinct land cells without changing their source points."""
import math

MIN_SHORE_CLEARANCE_KM = 0.25
MIN_DRY_CORE_FRACTION = 0.90


def dry_city_cells(grid):
    """Land centres with room for urban artwork inside the shoreline used by water.js."""
    from shapely import make_valid
    from shapely.geometry import Point, Polygon
    from shapely.prepared import prep

    map_shapes = grid.w["au"]
    # Match water.js's even–odd fill for the domestic coast and fresh lakes.
    regions = []
    for ring in map_shapes["coast"] + map_shapes.get("lakes", []):
        boundary = Polygon(ring)
        regions.append(boundary if boundary.is_valid else make_valid(boundary))
    # Combining in pairs avoids rebuilding the whole mainland for each island.
    while len(regions) > 1:
        pairs = [a.symmetric_difference(b) for a, b in zip(regions[::2], regions[1::2])]
        if len(regions) % 2:
            pairs.append(regions[-1])
        regions = pairs
    # A zero buffer discards collapsed line fragments retained by make_valid.
    land = regions[0].buffer(0)
    prepared_land, shore = prep(land), land.boundary

    # drawCityTile uses 0.78 of a hex radius. The central half is the opaque
    # urban core. Allow narrow inlets along its edge, with the shoreline clip
    # protecting the artwork. Twice the coast simplification tolerance keeps
    # the centre clear of ambiguities introduced by generalisation.
    radius = grid.r * 0.78 * 0.5
    corners = [(radius * math.cos(math.radians(60*k-90)), radius * math.sin(math.radians(60*k-90)))
               for k in range(6)]
    dry = set()
    for cell in grid.land:
        if grid.w["water"][cell]:
            continue
        x, y = grid.cells[cell]
        core = Polygon([(x+dx, y+dy) for dx, dy in corners])
        if prepared_land.covers(core):
            dry.add(cell)
            continue
        centre = Point(x, y)
        if (prepared_land.covers(centre) and centre.distance(shore) >= MIN_SHORE_CLEARANCE_KM
                and core.intersection(land).area >= MIN_DRY_CORE_FRACTION * core.area):
            dry.add(cell)
    return dry


def minimum_cost_assignment(costs):
    """Rectangular Hungarian algorithm. Return one distinct column per row."""
    rows, cols = len(costs), len(costs[0])
    if cols < rows:
        raise ValueError(f"Only {cols} candidate cells for {rows} settlement centres")
    # Row and column potentials keep the reduced edge costs non-negative.
    # Column zero holds the city being inserted; real cells are numbered 1..cols.
    row_price = [0.0] * (rows+1)
    col_price = [0.0] * (cols+1)
    occupant = [0] * (cols+1)
    predecessor = [0] * (cols+1)
    for row in range(1, rows+1):
        occupant[0] = row
        best = [math.inf] * (cols+1)
        visited = [False] * (cols+1)
        col = 0
        while occupant[col]:
            visited[col] = True
            active = occupant[col]
            next_col, step = 0, math.inf
            for target in range(1, cols+1):
                if visited[target]:
                    continue
                cost = costs[active-1][target-1] - row_price[active] - col_price[target]
                if cost < best[target]:
                    best[target], predecessor[target] = cost, col
                if best[target] < step:
                    next_col, step = target, best[target]
            for target in range(cols+1):
                if visited[target]:
                    row_price[occupant[target]] += step
                    col_price[target] -= step
                else:
                    best[target] -= step
            col = next_col
        # Follow the cheapest alternating path back from its empty cell.
        while col:
            previous = predecessor[col]
            occupant[col] = occupant[previous]
            col = previous
    return {row-1: col-1 for col, row in enumerate(occupant) if col and row}


def assign_city_cells(grid, cities):
    """Minimize the sum of squared map displacements across each jurisdiction.

    An isolated city's nearest eligible centre is also optimal for the group.
    For neighbours, swapping a reversed pair always reduces squared distance,
    so smaller towns cannot be pushed past each other by population order.
    """
    dry = dry_city_cells(grid)
    for state, state_cells in grid.lands.items():
        group = sorted((c for c in cities if c["states"][0] == state), key=lambda c: c["id"])
        if not group:
            continue
        tiles = sorted(dry.intersection(state_cells))
        costs = [[(c["x"]-grid.cells[t][0])**2 + (c["y"]-grid.cells[t][1])**2
                  for t in tiles] for c in group]
        assignment = minimum_cost_assignment(costs)
        for i, city in enumerate(group):
            city["cell"] = tiles[assignment[i]]
