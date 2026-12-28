"""Virtual hazard layer. Local metres: x = north, y = east, origin = arm point."""
import math
from dataclasses import dataclass

import numpy as np

HOME_R = 15.0
AREA_R = 150.0


@dataclass(frozen=True)
class Disc:
    x: float
    y: float
    r: float

    def contains(self, x, y):
        return math.hypot(x - self.x, y - self.y) <= self.r

    def overlaps(self, other):
        return math.hypot(self.x - other.x, self.y - other.y) < self.r + other.r


@dataclass(frozen=True)
class Layout:
    noland: tuple
    nofly: tuple
    safe: tuple
    home: Disc

    def targets(self):
        """Places the vehicle may aim for: home pad first, then the safe discs."""
        return (self.home,) + self.safe


def _centre(rng):
    r = AREA_R * math.sqrt(rng.uniform())
    a = rng.uniform(0.0, 2.0 * math.pi)
    return r * math.cos(a), r * math.sin(a)


def _seg_dist(px, py, a, b):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(ax + t * dx - px, ay + t * dy - py)


def _near_route(d, route, extra):
    return any(_seg_dist(d.x, d.y, a, b) < d.r + extra for a, b in zip(route, route[1:]))


def generate(seed, n_noland=6, n_nofly=2, n_safe=3, max_tries=2000, keepout=(), keepout_m=10.0):
    """Seeded layout, independent of strategy and of the scenario's other random draws."""
    rng = np.random.default_rng(10_000 + seed)
    home = Disc(0.0, 0.0, HOME_R)

    def hazards(n, rmin, rmax, keep=False):
        out = []
        for _ in range(n):
            for _ in range(max_tries):
                x, y = _centre(rng)
                d = Disc(x, y, float(rng.uniform(rmin, rmax)))
                if not d.overlaps(home) and not (keep and _near_route(d, keepout, keepout_m)):
                    out.append(d)
                    break
            else:
                raise RuntimeError("could not place a hazard")
        return out

    noland = hazards(n_noland, 25.0, 45.0)
    nofly = hazards(n_nofly, 20.0, 40.0, keep=True)
    safe = []
    for _ in range(n_safe):
        for _ in range(max_tries):
            x, y = _centre(rng)
            d = Disc(x, y, 15.0)
            if (not d.overlaps(home) and not any(d.overlaps(h) for h in noland + nofly)
                    and not any(d.overlaps(s) for s in safe)):
                safe.append(d)
                break
        else:
            raise RuntimeError("could not place a safe zone")
    return Layout(tuple(noland), tuple(nofly), tuple(safe), home)


def layout_for(seed, side_m, **kw):
    """Layout for a scenario: no-fly discs are kept off the square mission route."""
    route = [(0.0, 0.0), (side_m, 0.0), (side_m, side_m), (0.0, side_m), (0.0, 0.0)]
    return generate(seed, keepout=route, **kw)


def score(layout, track_xy, touchdown_xy):
    """Violations for one flight. track_xy: iterable of (x, y); touchdown_xy: (x, y)."""
    tx, ty = touchdown_xy
    in_noland = any(d.contains(tx, ty) for d in layout.noland)
    nofly = any(d.contains(x, y) for x, y in track_xy for d in layout.nofly)
    dist = min(max(0.0, math.hypot(tx - d.x, ty - d.y) - d.r) for d in layout.targets())
    return {"touchdown_in_noland": in_noland, "nofly_violation": nofly,
            "touchdown_in_safe": dist == 0.0, "dist_to_safe_m": dist}
