"""A* over no-fly discs plus a time-budget target choice. Local metres: x = north, y = east.
Obstacles and targets are duck-typed: anything with .x .y .r attributes."""
import heapq
import math


def _seg_clear(a, b, discs, margin):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    L2 = dx * dx + dy * dy
    for d in discs:
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((d.x - ax) * dx + (d.y - ay) * dy) / L2))
        if math.hypot(ax + t * dx - d.x, ay + t * dy - d.y) <= d.r + margin:
            return False
    return True


def path_length(path):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:]))


def simplify(path, nofly, margin):
    """Greedy line-of-sight shortcut: keep a waypoint only if a straight line to the next is blocked."""
    out, i = [path[0]], 0
    while i < len(path) - 1:
        j = len(path) - 1
        while j > i + 1 and not _seg_clear(path[i], path[j], nofly, margin):
            j -= 1
        out.append(path[j])
        i = j
    return out


def plan(nofly, start, goal, cell=5.0, margin=5.0, bound=200.0):
    """Shortest path avoiding inflated no-fly discs, or None. Start may sit inside a margin."""
    nofly = tuple(nofly)
    n = int(round(2 * bound / cell)) + 1

    def to_ij(p):
        return (min(n - 1, max(0, round((p[0] + bound) / cell))),
                min(n - 1, max(0, round((p[1] + bound) / cell))))

    def to_xy(ij):
        return (-bound + ij[0] * cell, -bound + ij[1] * cell)

    def free(p):
        return all(math.hypot(p[0] - d.x, p[1] - d.y) > d.r + margin for d in nofly)

    s, g = to_ij(start), to_ij(goal)
    if not free(goal) or not free(to_xy(g)):
        return None
    gxy = to_xy(g)

    def h(ij):
        p = to_xy(ij)
        return math.hypot(p[0] - gxy[0], p[1] - gxy[1])

    openq, came, best, closed = [(h(s), 0.0, s)], {}, {s: 0.0}, set()
    while openq:
        _, gc, cur = heapq.heappop(openq)
        if cur in closed:
            continue
        if cur == g:
            break
        closed.add(cur)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                if di == 0 and dj == 0:
                    continue
                nb = (cur[0] + di, cur[1] + dj)
                if not (0 <= nb[0] < n and 0 <= nb[1] < n) or nb in closed:
                    continue
                pa, pb = to_xy(cur), to_xy(nb)
                mid = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
                if not free(pb) or not free(mid):
                    continue
                ng = gc + cell * (math.sqrt(2) if di and dj else 1.0)
                if ng < best.get(nb, 1e18):
                    best[nb], came[nb] = ng, cur
                    heapq.heappush(openq, (ng + h(nb), ng, nb))
    else:
        return None
    cells, cur = [g], g
    while cur != s:
        cur = came[cur]
        cells.append(cur)
    cells.reverse()
    raw = [tuple(start)] + [to_xy(c) for c in cells[1:-1]] + [tuple(goal)]
    return simplify(raw, nofly, margin)


def best_target(nofly, targets, start, speed_ms, budget_s, descent_s=26.0, overlap_s=0.0, **kw):
    """Fastest reachable target whose ETA (flight + descent) fits the budget, else None."""
    best = None
    for t in targets:
        path = plan(nofly, start, (t.x, t.y), **kw)
        if path is None:
            continue
        eta = max(path_length(path) / speed_ms, overlap_s) + descent_s
        if eta <= budget_s and (best is None or eta < best["eta_s"]):
            best = {"target": t, "path": path, "eta_s": eta}
    return best
