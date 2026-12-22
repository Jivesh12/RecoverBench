from recoverbench.scenario import load, resolve


def test_same_seed_same_values():
    s = load("scenarios/gps_loss_01.yaml")
    assert resolve(s) == resolve(s)


def test_strategy_does_not_change_conditions():
    a = load("scenarios/gps_loss_01.yaml")
    b = a.model_copy(update={"strategy": "supervisor"})
    assert resolve(a) == resolve(b)


def test_different_seed_differs():
    a = load("scenarios/gps_loss_01.yaml")
    b = a.model_copy(update={"seed": 2})
    assert resolve(a) != resolve(b)
