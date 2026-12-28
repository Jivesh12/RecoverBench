from recoverbench.hazards import Disc
from recoverbench.supervisor import DrainDetector, decide


def _run(t_fault=60.0, rate=1.5):
    det, alarm, tte = DrainDetector(), None, None
    for i in range(1500):
        t = i * 0.1
        pct = max(50.0, 100 - 1.67 * t)                    # warm-up drain to the 50% floor
        if t > t_fault:
            pct = 50.0 - rate * (t - t_fault)
        a = det.update(t, round(pct))                      # telemetry arrives in whole percents
        if a is not None and alarm is None:
            alarm = a
        if alarm is not None and tte is None:
            tte = det.tte_s()
    return alarm, tte


def test_no_alarm_during_warmup_drain():
    det = DrainDetector()
    for i in range(400):
        assert det.update(i * 0.1, round(100 - 1.67 * i * 0.1)) is None


def test_alarm_and_tte():
    alarm, tte = _run()
    assert alarm is not None and 60.0 < alarm < 61.5
    assert 20 < tte < 40                                   # true value is about 31 s


def test_decide_divert_vs_land():
    near = Disc(50, 0, 15)
    d = decide((), [near], (0, 0), 5.0, 30.0, tte_s=60.0)
    assert d["action"] == "divert" and d["target"] == near
    assert decide((), [near], (0, 0), 5.0, 30.0, tte_s=40.0)["action"] == "land_now"


def test_v2_diverts_where_v1_cannot():
    near = Disc(50, 0, 15)
    assert decide((), [near], (0, 0), 5.0, 30.0, tte_s=40.0)["action"] == "land_now"
    assert decide((), [near], (0, 0), 5.0, 30.0, tte_s=40.0, safety=0.75, v2=True)["action"] == "divert"


def test_escape_point():
    import pytest
    from recoverbench.supervisor import escape_point
    nl = (Disc(0, 0, 30),)
    p, dist = escape_point(nl, (), (10, 0))
    assert p == pytest.approx((37.0, 0.0)) and dist == pytest.approx(27.0)
    assert escape_point(nl, (), (100, 0)) is None


def test_decide_escape():
    nl = (Disc(0, 0, 30),)
    d = decide((), [], (10, 0), 5.0, 30.0, tte_s=60.0, safety=0.75, v2=True, noland=nl)
    assert d["action"] == "divert" and d["kind"] == "escape"
    assert decide((), [], (10, 0), 5.0, 30.0, tte_s=20.0, safety=0.75, v2=True, noland=nl)["action"] == "land_now"
