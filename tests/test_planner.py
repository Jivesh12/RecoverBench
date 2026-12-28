import math
import pytest
from recoverbench.hazards import Disc
from recoverbench.planner import _seg_clear, best_target, path_length, plan


def test_straight_when_clear():
    p = plan((), (0, 0), (100, 0))
    assert p == [(0, 0), (100, 0)]


def test_detours_around_obstacle():
    wall = (Disc(50, 0, 20),)
    p = plan(wall, (0, 0), (100, 0))
    assert p is not None and len(p) > 2
    assert 100 < path_length(p) < 130
    assert all(_seg_clear(a, b, wall, 5.0) for a, b in zip(p, p[1:]))


def test_goal_inside_obstacle_is_none():
    assert plan((Disc(100, 0, 20),), (0, 0), (100, 0)) is None


def test_enclosed_goal_is_none():
    ring = tuple(Disc(100 + 40 * math.cos(a), 40 * math.sin(a), 20)
                 for a in [i * 2 * math.pi / 16 for i in range(16)])
    assert plan(ring, (0, 0), (100, 0)) is None


def test_best_target_respects_budget():
    near, far = Disc(50, 0, 15), Disc(0, 150, 15)
    got = best_target((), [far, near], (0, 0), 5.0, budget_s=60.0)
    assert got["target"] == near and got["eta_s"] == pytest.approx(36.0)
    assert best_target((), [far, near], (0, 0), 5.0, budget_s=30.0) is None
    assert best_target((), [far, near], (0, 0), 5.0, budget_s=100.0)["target"] == near
