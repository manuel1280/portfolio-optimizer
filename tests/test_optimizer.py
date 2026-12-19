import numpy as np
import pandas as pd
import pytest

from app.errors import PortfolioError
from app.optimizer import optimize_portfolio, portfolio_cvar


@pytest.fixture
def returns() -> pd.DataFrame:
    """Five assets whose average return grows with their risk."""
    rng = np.random.default_rng(7)
    scale = np.array([0.001, 0.005, 0.010, 0.015, 0.020])
    data = rng.normal(scale * 0.08, scale, size=(500, 5))
    data -= data.mean(axis=0) - scale * 0.08
    return pd.DataFrame(data, columns=list("ABCDE"))


def equal_weight_cvar(returns):
    return portfolio_cvar(returns.to_numpy(), np.full(5, 0.2))


def solve(returns, risk_level, max_weight):
    result = optimize_portfolio(returns, risk_level, max_weight)
    return np.array([result[ticker] for ticker in returns.columns])


def test_weights_respect_every_constraint(returns):
    weights = solve(returns, 1.0, 0.4)

    assert weights.sum() == pytest.approx(1, abs=1e-5)
    assert weights.min() >= 0
    assert weights.max() <= 0.4
    assert portfolio_cvar(returns.to_numpy(), weights) <= equal_weight_cvar(returns) + 1e-6


def test_loose_risk_limit_fills_the_highest_returns_first(returns):
    assert solve(returns, 100, 0.4) == pytest.approx([0, 0, 0.2, 0.4, 0.4])


def test_more_risk_never_lowers_the_return(returns):
    means = returns.mean().to_numpy()
    achieved = [means @ solve(returns, level, 0.5) for level in (0.6, 0.8, 1.0, 1.5)]

    assert achieved == sorted(achieved)
    assert achieved[0] < achieved[-1]


def test_no_random_portfolio_beats_the_optimum(returns):
    daily, means = returns.to_numpy(), returns.mean().to_numpy()
    best = means @ solve(returns, 1.0, 0.4)

    candidates = np.random.default_rng(1).dirichlet(np.ones(5), size=5000)
    limit = equal_weight_cvar(returns)
    valid = [w for w in candidates if w.max() <= 0.4 and portfolio_cvar(daily, w) <= limit]

    assert len(valid) > 100
    assert max(means @ w for w in valid) <= best + 1e-9


def test_cvar_is_the_average_of_the_worst_days():
    daily = np.linspace(-0.10, 0.09, 40).reshape(-1, 1)
    assert portfolio_cvar(daily, np.array([1.0])) == pytest.approx(-daily[:2].mean())


def test_unreachable_risk_reports_the_lowest_possible(returns):
    with pytest.raises(PortfolioError, match="lowest possible risk_level is") as error:
        optimize_portfolio(returns, 0.01, 0.4)

    # The suggested value must actually work.
    suggested = float(str(error.value).split()[-1].rstrip("."))
    solve(returns, suggested, 0.4)


def test_max_weight_too_small_to_invest_everything(returns):
    with pytest.raises(PortfolioError, match="at least 0.2000"):
        optimize_portfolio(returns, 1.0, 0.1)


def test_equal_weight_is_the_only_option_at_the_smallest_cap(returns):
    assert solve(returns, 100, 0.2) == pytest.approx([0.2] * 5)


@pytest.mark.parametrize("max_weight", [0.2, 0.3, 0.6, 1.0])
def test_risk_level_one_always_has_a_solution(returns, max_weight):
    assert solve(returns, 1.0, max_weight).sum() == pytest.approx(1, abs=1e-5)


def test_assets_that_never_lose(returns):
    assert solve(returns.abs() + 0.001, 1.0, 0.5).sum() == pytest.approx(1, abs=1e-5)
