"""Per-session / per-day dispatch of flexible loads on known day-ahead prices.

Day-ahead prices for day D are published around 12:45 on D-1, so every decision window below
(EV sessions starting 18:00, days starting 00:00) has all its prices known in advance.
Heat demand is assumed perfectly known within the day (optimistic, stated in the README).
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import lil_matrix


def ev_smart(prices: np.ndarray, energy_kwh: float, p_max: float) -> np.ndarray:
    """Cheapest-hours charging in one session: exact optimum for a single energy need with a power limit."""
    n = len(prices)
    if energy_kwh > p_max * n + 1e-9:
        raise ValueError("session too short for the energy need")
    x = np.zeros(n)
    rest = energy_kwh
    for i in np.argsort(prices, kind="stable"):
        if rest <= 1e-12:
            break
        x[i] = min(p_max, rest)
        rest -= x[i]
    return x


def ev_unmanaged(n: int, energy_kwh: float, p_max: float) -> np.ndarray:
    """Charge at full power from plug-in until full."""
    x = np.zeros(n)
    rest = energy_kwh
    for i in range(n):
        x[i] = min(p_max, rest)
        rest -= x[i]
        if rest <= 1e-12:
            break
    if rest > 1e-9:
        raise ValueError("session too short for the energy need")
    return x


def hp_tank_day(prices, heat, cop, q_max, store_kwh, soc0=0.5):
    """Heat-pump heat output per hour with a lossless hot-water / buffer store, cyclic within the day.

    Variables: q_t (heat output, kWh_th) and s_t (store level after hour t). Minimise sum p_t q_t / cop_t.
    Returns heat output per hour. With store_kwh == 0 the heat output equals demand.
    """
    prices, heat, cop = (np.asarray(a, dtype=float) for a in (prices, heat, cop))
    n = len(prices)
    if store_kwh <= 0:
        return heat.copy()
    c = np.concatenate([prices / cop, np.zeros(n)])
    a = lil_matrix((n, 2 * n))
    b = np.zeros(n)
    s0 = soc0 * store_kwh
    for t in range(n):
        a[t, t] = 1.0          # q_t
        a[t, n + t] = -1.0     # -s_t
        if t > 0:
            a[t, n + t - 1] = 1.0
            b[t] = heat[t]
        else:
            b[t] = heat[t] - s0
    bounds = [(0.0, q_max)] * n + [(0.0, store_kwh)] * (n - 1) + [(s0, s0)]
    r = linprog(c, A_eq=a.tocsr(), b_eq=b, bounds=bounds, method="highs")
    if r.status != 0:
        raise RuntimeError(f"heat-pump LP failed: {r.message}")
    return r.x[:n]


def battery_day(prices, load, e_max, p_max, eta_c=0.95, eta_d=0.95, soc0=0.5):
    """Behind-the-meter battery on the retail price: grid charging allowed, no export (discharge <= load).

    Returns (charge, discharge) in kWh per hour. Cyclic state of charge within the day.
    """
    prices, load = np.asarray(prices, dtype=float), np.asarray(load, dtype=float)
    n = len(prices)
    c = np.concatenate([prices, -prices, np.zeros(n)])
    a = lil_matrix((n, 3 * n))
    b = np.zeros(n)
    s0 = soc0 * e_max
    for t in range(n):
        a[t, t] = eta_c
        a[t, n + t] = -1.0 / eta_d
        a[t, 2 * n + t] = -1.0
        if t > 0:
            a[t, 2 * n + t - 1] = 1.0
        else:
            b[t] = -s0
    bounds = ([(0.0, p_max)] * n + [(0.0, min(p_max, float(l))) for l in load]
              + [(0.0, e_max)] * (n - 1) + [(s0, s0)])
    r = linprog(c, A_eq=a.tocsr(), b_eq=b, bounds=bounds, method="highs")
    if r.status != 0:
        raise RuntimeError(f"battery LP failed: {r.message}")
    return r.x[:n], r.x[n:2 * n]
