import math
import random

import pytest

from bondengine import elasticity as el


def test_recovers_known_constant_elasticity():
    rng = random.Random(1)
    ps = [95 + i * 0.5 for i in range(30)]
    qs = [1e6 * p ** -6.0 * math.exp(rng.gauss(0, 0.01)) for p in ps]
    fit = el.fit_constant_elasticity(ps, qs)
    assert abs(fit.elasticity - (-6.0)) < 3 * fit.std_err + 0.05 and fit.r2 > 0.99


def test_arc_and_revenue_and_markup():
    assert math.isclose(el.arc_elasticity(10, 100, 11, 90), (-10 / 190) / (1 / 21))
    assert math.isclose(el.revenue_change(-1.0, 0.1), 0.0, abs_tol=1e-12)    # unit elasticity: revenue flat
    assert el.revenue_change(-2.0, 0.1) < 0 < el.revenue_change(-0.5, 0.1)
    assert el.optimal_markup(-4) == 0.25 and el.optimal_markup(-0.8) is None


def test_chain_rule_direction():
    assert el.quantity_response_to_yield_shift(-5, 6.0, 50.0, 0.001) > 0     # yields up => price down => demand up
    assert el.quantity_response_to_yield_shift(-5, 6.0, 50.0, 0.0) == 0
    assert el.yield_elasticity_of_price(5.0, 0.07) == pytest.approx(-0.35)


def test_bad_inputs():
    with pytest.raises(ValueError):
        el.fit_constant_elasticity([1, 1, 1], [1, 2, 3])
    with pytest.raises(ValueError):
        el.fit_constant_elasticity([1, 2], [1, 2])
    with pytest.raises(ValueError):
        el.fit_constant_elasticity([1, 2, -3], [1, 2, 3])
