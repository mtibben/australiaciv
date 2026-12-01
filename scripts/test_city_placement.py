"""Run with the map builder's Python environment: python -m unittest discover -s scripts."""
import itertools
import json
import math
import unittest

from shapely import make_valid
from shapely.geometry import Point, Polygon
from shapely.strtree import STRtree

from build_game_places import Grid, OUT
from city_placement import assign_city_cells, minimum_cost_assignment


class CityPlacementTest(unittest.TestCase):
    def test_joint_cost_against_exhaustive_assignment(self):
        costs = [[4, 9, 100, 324], [0, 25, 144, 400], [256, 121, 16, 16]]
        assigned = minimum_cost_assignment(costs)
        actual = sum(row[assigned[i]] for i, row in enumerate(costs))
        optimum = min(sum(row[t] for row, t in zip(costs, tiles))
                      for tiles in itertools.permutations(range(4), 3))
        self.assertEqual(actual, optimum)
        self.assertEqual(len(set(assigned.values())), len(costs))

    def test_102_city_cores_on_rendered_land_in_geographic_order(self):
        world = json.loads((OUT / "world.json").read_text())
        grid = Grid(world)
        cities = json.loads((OUT / "cities.json").read_text())
        published = [c["cell"] for c in cities]
        assign_city_cells(grid, cities)
        self.assertEqual(published, [c["cell"] for c in cities])
        cores = {c["cell"] for c in cities}
        self.assertEqual(len(cores), 102)
        # Compare each selected core locally with the original individual
        # shore rings, independently of the nationwide mask used by the solver.
        shore = [Polygon(r) for r in world["au"]["coast"] + world["au"]["lakes"]]
        shore = [p if p.is_valid else make_valid(p) for p in shore]
        rings = STRtree(shore)
        for c in cities:
            tile = c["cell"]
            self.assertIn(tile, grid.lands[c["states"][0]], c["name"])
            self.assertEqual(world["water"][tile], 0, c["name"])
            x, y = grid.cells[tile]
            radius = grid.r * 0.78 * 0.5
            core = Polygon([(x + radius*math.cos(math.radians(n*60-90)),
                             y + radius*math.sin(math.radians(n*60-90))) for n in range(6)])
            local_land = Polygon()
            for i in rings.query(core, predicate="intersects"):
                local_land = local_land.symmetric_difference(core.intersection(shore[i]))
            self.assertTrue(local_land.covers(Point(x, y).buffer(0.25)), c["name"])
            self.assertGreaterEqual(local_land.area / core.area, 0.9, c["name"])

        # Burnie, Ulverstone and Devonport were being placed west/east/middle
        # by a population-first assignment. Preserve their surveyed west–east order.
        xs = {c["id"]: grid.cells[c["cell"]][0] for c in cities}
        self.assertLess(xs["burnie-somerset"], xs["ulverstone"])
        self.assertLess(xs["ulverstone"], xs["devonport"])
        for a, b in itertools.combinations(cities, 2):
            dx, dy = a["x"]-b["x"], a["y"]-b["y"]
            x1, y1 = grid.cells[a["cell"]]
            x2, y2 = grid.cells[b["cell"]]
            if math.hypot(dx, dy) <= 80:
                order = dx*(x1-x2) if abs(dx) >= abs(dy) else dy*(y1-y2)
                self.assertGreater(order, 0, (a["name"], b["name"]))
            if a["states"][0] == b["states"][0]:
                self.assertGreaterEqual(dx*(x1-x2) + dy*(y1-y2), -1e-7, (a["name"], b["name"]))


if __name__ == "__main__":
    unittest.main()
