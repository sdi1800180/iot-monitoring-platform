import random

import pytest

from backend.risk import evaluate_risk
from simulators.sensor import main, make_reading


@pytest.mark.parametrize("scenario,risk", [("low", "LOW_RISK"), ("medium", "MEDIUM_RISK"), ("high", "HIGH_RISK")])
def test_synthetic_scenarios_produce_expected_risk(scenario, risk):
    rng = random.Random(42)
    for _ in range(100):
        assert evaluate_risk(make_reading(scenario, 37, 23, rng)) == risk


@pytest.mark.parametrize("args", [
    ["--interval", "0"], ["--interval", "nan"], ["--interval", "inf"],
    ["--count", "-1"], ["--device-id", "invalid/id"], ["--lat", "91"],
    ["--lon", "nan"], ["--port", "65536"],
])
def test_bad_arguments_are_rejected_before_connection(args):
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 2
