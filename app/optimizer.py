"""Mean-CVaR portfolio optimization (Rockafellar and Uryasev, 2000).

Maximize the average daily return of a long-only, fully invested portfolio,
subject to a limit on its 95% daily CVaR and on the weight of each asset.

The risk limit is relative to the equal-weight portfolio of the same assets:
1.0 allows as much CVaR as splitting the money equally, 0.8 allows 20% less.

CVaR is the average loss on the worst 5% of days. Rockafellar and Uryasev showed
that it can be written with linear constraints by adding one free variable `alpha`
(which ends up at the VaR) and one variable `u_t` per day (the loss beyond alpha):

    CVaR = min over alpha of  alpha + sum(u_t) / ((1 - confidence) * T)
    with  u_t >= loss_t - alpha   and   u_t >= 0

The problem is therefore a linear program, and any solution found is a global optimum.
"""

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linprog

from app.errors import PortfolioError

CONFIDENCE = 0.95
# Heroku cuts requests at 30 seconds and an infeasible request solves twice.
SOLVER_SECONDS = 10
WEIGHT_DECIMALS = 6
INFEASIBLE = 2


def optimize_portfolio(
    returns: pd.DataFrame, risk_level: float, max_weight: float
) -> dict[str, float]:
    """Return the weight of each ticker. See the module docstring for `risk_level`."""
    assets = returns.shape[1]
    if assets * max_weight < 1 - 1e-9:
        raise PortfolioError(
            f"max_weight={max_weight:g} cannot add up to 100% with {assets} assets; "
            f"it must be at least {1 / assets:.4f}."
        )

    daily = returns.to_numpy()
    # If equal weights have no tail loss, the limit is zero: no tail loss allowed either.
    equal_weight_cvar = max(portfolio_cvar(daily, np.full(assets, 1 / assets)), 0)

    result = _solve(daily, max_weight, risk_limit=risk_level * equal_weight_cvar)
    if result.status == INFEASIBLE:
        lowest = _solve(daily, max_weight, risk_limit=None)
        if lowest.status == 0:
            message = (
                f"No portfolio meets risk_level={risk_level:g} with max_weight={max_weight:g}."
            )
            if equal_weight_cvar > 0:
                minimum = np.ceil(lowest.fun / equal_weight_cvar * 1000) / 1000
                message += f" The lowest possible risk_level is {minimum:.3f}."
            raise PortfolioError(message)
        result = lowest
    if result.status != 0:
        raise RuntimeError(f"Solver stopped without a solution: {result.message}")

    weights = np.clip(result.x[:assets], 0, max_weight).round(WEIGHT_DECIMALS)
    return {ticker: float(weight) for ticker, weight in zip(returns.columns, weights)}


def portfolio_cvar(daily: np.ndarray, weights: np.ndarray) -> float:
    """CVaR of a given portfolio, computed from its sorted losses, without the solver."""
    losses = np.sort(-(daily @ weights))[::-1]
    tail = (1 - CONFIDENCE) * len(losses)
    whole = int(np.floor(tail + 1e-9))
    partial = max(tail - whole, 0.0)
    total = losses[:whole].sum() + (partial * losses[whole] if whole < len(losses) else 0)
    return float(total / tail)


def _solve(daily: np.ndarray, max_weight: float, risk_limit: float | None):
    """Maximize return under `risk_limit`, or minimize CVaR when there is no limit.

    The variables are, in order: the weights, alpha, and one u_t per day.
    """
    days, assets = daily.shape
    cvar = np.concatenate([np.zeros(assets), [1.0], np.full(days, 1 / ((1 - CONFIDENCE) * days))])

    # u_t >= -r_t.w - alpha, written as -r_t.w - alpha - u_t <= 0
    constraints = sparse.hstack(
        [sparse.csr_matrix(-daily), -np.ones((days, 1)), -sparse.identity(days)], format="csr"
    )
    limits = np.zeros(days)

    if risk_limit is None:
        objective = cvar
    else:
        objective = np.concatenate([-daily.mean(axis=0), np.zeros(days + 1)])
        constraints = sparse.vstack([constraints, cvar], format="csr")
        limits = np.append(limits, risk_limit)

    fully_invested = np.concatenate([np.ones(assets), np.zeros(days + 1)]).reshape(1, -1)
    bounds = [(0, max_weight)] * assets + [(None, None)] + [(0, None)] * days

    return linprog(
        objective,
        A_ub=constraints,
        b_ub=limits,
        A_eq=fully_invested,
        b_eq=[1],
        bounds=bounds,
        method="highs",
        options={"time_limit": SOLVER_SECONDS},
    )
