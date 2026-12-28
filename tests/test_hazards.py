import pytest
from recoverbench.hazards import Disc, Layout, generate, score


def test_same_seed_same_layout():
    assert generate(5) == generate(5)


def test_seeds_differ():
    assert generate(1) != generate(2)


def test_targets_clear_of_hazards():
    for seed in range(1, 101):
        L = generate(seed)
        for t in L.targets():
            for h in L.noland + L.nofly:
                assert not t.overlaps(h), seed


def test_counts():
    L = generate(3, n_noland=4, n_nofly=1, n_safe=2)
    assert (len(L.noland), len(L.nofly), len(L.safe)) == (4, 1, 2)


def test_score_by_hand():
    L = Layout(noland=(Disc(100, 0, 20),), nofly=(Disc(0, 100, 10),),
               safe=(Disc(-100, 0, 15),), home=Disc(0, 0, 15))
    s = score(L, [(0, 0), (50, 0)], (100, 5))
    assert s["touchdown_in_noland"] and not s["nofly_violation"] and not s["touchdown_in_safe"]
    s = score(L, [(0, 95), (0, 100)], (-100, 0))
    assert s["nofly_violation"] and s["touchdown_in_safe"] and not s["touchdown_in_noland"]
    assert s["dist_to_safe_m"] == 0.0
    assert score(L, [], (0, 50))["dist_to_safe_m"] == pytest.approx(35.0)


def test_nofly_clear_of_mission_route():
    from recoverbench.hazards import _near_route, layout_for
    route = [(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)]
    for seed in range(1, 51):
        assert not any(_near_route(h, route, 0.0) for h in layout_for(seed, 100.0).nofly), seed
