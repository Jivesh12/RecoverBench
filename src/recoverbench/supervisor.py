"""Shared battery-drain detector and the supervisor's divert-or-land decision. Pure logic, no I/O."""
import math

import numpy as np

try:
    from recoverbench.planner import best_target, path_length, plan
except ImportError:          # inside the container the modules are top-level
    from planner import best_target, path_length, plan


class DrainDetector:
    """Alarm when battery remaining falls drop_pct below its settled level (after warmup_s)."""

    def __init__(self, warmup_s=45.0, drop_pct=1.0, window_s=6.0):
        self.warmup_s, self.drop_pct, self.window_s = warmup_s, drop_pct, window_s
        self.t0 = self.base = self.alarm_t = None
        self.samples = []

    def update(self, t, pct):
        """t in simulated seconds. Returns alarm time (sim s) once triggered, else None."""
        if self.t0 is None:
            self.t0 = t
        self.samples = [s for s in self.samples if t - s[0] <= self.window_s] + [(t, pct)]
        if t - self.t0 < self.warmup_s:
            return None
        if self.base is None:
            self.base = pct
        if self.alarm_t is None and pct <= self.base - self.drop_pct:
            self.alarm_t = t
        return self.alarm_t

    def tte_s(self):
        """Seconds to empty from the slope of readings since the drop began (needs >= 2 s of them)."""
        if self.base is None or self.alarm_t is None:
            return None
        post = [(t, p) for t, p in self.samples if p <= self.base - 0.2]
        if len(post) < 3 or post[-1][0] - post[0][0] < 2.0:
            return None
        ts, ps = zip(*post)
        slope = float(np.polyfit(ts, ps, 1)[0])
        return ps[-1] / -slope if slope < -1e-6 else None

LOW_ALT_M, DESCENT_MS = 8.0, 1.5


def escape_point(noland, nofly, pos, margin=5.0):
    """Nearest point just outside the no-land disc(s) containing pos: (point, distance), or None."""
    best = None
    for d in noland:
        dx, dy = pos[0] - d.x, pos[1] - d.y
        if math.hypot(dx, dy) > d.r + margin:
            continue
        n = math.hypot(dx, dy) or 1e-6
        R = d.r + margin + 2.0
        p = (d.x + dx / n * R, d.y + dy / n * R)
        if any(math.hypot(p[0] - e.x, p[1] - e.y) <= e.r + margin for e in tuple(noland) + tuple(nofly)):
            continue
        dist = math.hypot(p[0] - pos[0], p[1] - pos[1])
        if best is None or dist < best[1]:
            best = (p, dist)
    return best


def decide(nofly, targets, pos_xy, speed_ms, alt_m, tte_s, margin_s=5.0, safety=1.0, v2=False, noland=()):
    """Divert to the fastest reachable safe target if it fits the time budget; else, if standing in a
    no-land zone (and noland is given), step out of it; else land now.
    v2: descend to LOW_ALT_M while flying, then land (time = max(flight, descent) + final descent)."""
    if v2:
        overlap_s, descent_s = max(0.0, alt_m - LOW_ALT_M) / DESCENT_MS, LOW_ALT_M / 1.0 + 1.0
    else:
        overlap_s, descent_s = 0.0, alt_m / 1.1 + 2.0
    budget = tte_s * safety - margin_s
    got = best_target(nofly, targets, pos_xy, speed_ms, budget, descent_s=descent_s, overlap_s=overlap_s)
    if got is not None:
        return {"action": "divert", "kind": "safe", **got}
    esc = escape_point(noland, nofly, pos_xy) if noland else None
    if esc is not None:
        path = plan(nofly, pos_xy, esc[0])
        if path is not None:
            eta = max(path_length(path) / speed_ms, overlap_s) + descent_s
            if eta <= budget:
                return {"action": "divert", "kind": "escape", "target": None, "path": path, "eta_s": eta}
    return {"action": "land_now"}
