"""Annual cost of household loads under fixed and dynamic tariffs, unmanaged vs optimised."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .data import TZ, base_load
from .loads import EV, HeatPump, heat_demand
from .optim import battery_day, ev_smart, ev_unmanaged, hp_tank_day
from .tariff import Tariff

WINDOWS = {
    "2023": ("2023-01-01", "2024-01-01"),
    "2024": ("2024-01-01", "2025-01-01"),
    "2025": ("2025-01-01", "2026-01-01"),
    "Nov25-Oct26": ("2025-11-01", "2026-11-01"),
}
REFERENCE_YEARS = ("2023", "2024", "2025")


@dataclass
class Household:
    base_kwh: float = 3500.0          # ASSUMPTION: BDEW reference household consumption
    hp: HeatPump = field(default_factory=HeatPump)
    ev: EV = field(default_factory=EV)
    store_kwh_th: float = 10.0        # ASSUMPTION: ~430 l buffer at 20 K usable spread
    battery_kwh: float = 10.0         # ASSUMPTION
    battery_kw: float = 5.0
    battery_eta: float = 0.95         # per direction, 90.25 % round trip


def window_frame(df: pd.DataFrame, name: str) -> pd.DataFrame:
    start, end = WINDOWS[name]
    s = pd.Timestamp(start, tz=TZ).tz_convert("UTC")
    e = pd.Timestamp(end, tz=TZ).tz_convert("UTC")
    w = df[(df.index >= s) & (df.index < e)].copy()
    expected = int((e - s) / pd.Timedelta("1h"))
    if len(w) != expected:
        raise ValueError(f"window {name}: {len(w)} of {expected} hours")
    w["local_date"] = w.index.tz_convert(TZ).date
    w["local_hour"] = w.index.tz_convert(TZ).hour
    return w


def reference_degree_hours(df: pd.DataFrame, base_c: float = 15.0) -> float:
    vals = []
    for y in REFERENCE_YEARS:
        w = window_frame(df, y)
        vals.append(float((base_c - w.temp_c).clip(lower=0).sum()) * 8760 / len(w))
    return float(np.mean(vals))


def ev_profiles(w: pd.DataFrame, ev: EV, always_plugged: bool = False):
    """Unmanaged and smart EV charging [kWh per hour] over the window; sessions are within the window."""
    price = w.price_eur_mwh.to_numpy()
    idx_by_day = {d: np.flatnonzero(w.local_date.to_numpy() == d) for d in pd.unique(w.local_date)}
    days = list(idx_by_day)
    daily = ev.annual_kwh / 365.0
    unm = np.zeros(len(w))
    smt = np.zeros(len(w))
    hours = w.local_hour.to_numpy()
    for i, d in enumerate(days):
        if always_plugged:
            sess = idx_by_day[d]
        else:
            if i + 1 >= len(days):
                break
            today, nxt = idx_by_day[d], idx_by_day[days[i + 1]]
            sess = np.concatenate([today[hours[today] >= ev.arrive_hour], nxt[hours[nxt] < ev.depart_hour]])
        unm[sess] += ev_unmanaged(len(sess), daily, ev.charger_kw)
        smt[sess] += ev_smart(price[sess], daily, ev.charger_kw)
    return unm, smt


def hp_profiles(w: pd.DataFrame, hd: pd.DataFrame, q_max: float, store_kwh: float, tariff_price: np.ndarray):
    """Unmanaged and optimised heat-pump electricity [kWh per hour]."""
    heat = hd.heat_kwh_th.to_numpy()
    cop = hd.cop.to_numpy()
    unm = heat / cop
    q = np.zeros(len(w))
    for d in pd.unique(w.local_date):
        ix = np.flatnonzero(w.local_date.to_numpy() == d)
        q[ix] = hp_tank_day(tariff_price[ix], heat[ix], cop[ix], q_max, store_kwh)
    return unm, q / cop


def battery_profile(w: pd.DataFrame, load: np.ndarray, hh: Household, price_ct: np.ndarray):
    ch = np.zeros(len(w))
    dis = np.zeros(len(w))
    for d in pd.unique(w.local_date):
        ix = np.flatnonzero(w.local_date.to_numpy() == d)
        ch[ix], dis[ix] = battery_day(price_ct[ix], load[ix], hh.battery_kwh, hh.battery_kw, hh.battery_eta, hh.battery_eta)
    return ch, dis


def cost_row(window: str, asset: str, mode: str, kwh: np.ndarray, price_ct: np.ndarray, fixed_ct: float, hours: int) -> dict:
    scale = 8760 / hours
    energy = float(kwh.sum())
    dyn = float((kwh * price_ct).sum()) / 100
    return {"window": window, "asset": asset, "mode": mode, "kwh_per_year": energy * scale,
            "dynamic_eur_per_year": dyn * scale, "fixed_eur_per_year": energy * fixed_ct / 100 * scale,
            "avg_dynamic_ct": 100 * dyn / energy if energy else np.nan, "fixed_ct": fixed_ct}


def run_window(df: pd.DataFrame, name: str, hh: Household, tariff: Tariff, ref_dh: float, q_max: float | None = None):
    """Returns (cost rows, hourly frame) for one window."""
    w = window_frame(df, name)
    n = len(w)
    p_ct = tariff.dynamic_ct(w.price_eur_mwh).to_numpy()
    fixed = tariff.fixed_ct(w.price_eur_mwh)
    hd = heat_demand(w.temp_c, hh.hp, ref_dh)
    if q_max is None:
        q_max = hh.hp.oversize * float(hd.heat_kwh_th.max())
    base = base_load(w.index, _shape(), hh.base_kwh).to_numpy()
    ev_u, ev_s = ev_profiles(w, hh.ev)
    hp_u, hp_s = hp_profiles(w, hd, q_max, hh.store_kwh_th, p_ct)
    rows = [cost_row(name, "base load", "inflexible", base, p_ct, fixed, n),
            cost_row(name, "EV", "unmanaged", ev_u, p_ct, fixed, n),
            cost_row(name, "EV", "smart", ev_s, p_ct, fixed, n),
            cost_row(name, "heat pump", "unmanaged", hp_u, p_ct, fixed, n),
            cost_row(name, "heat pump", f"smart ({hh.store_kwh_th:g} kWh_th store)", hp_s, p_ct, fixed, n)]
    hh_smart = base + ev_s + hp_s
    ch, dis = battery_profile(w, hh_smart, hh, p_ct)
    net = hh_smart + ch - dis
    rows.append(cost_row(name, "household", "all unmanaged", base + ev_u + hp_u, p_ct, fixed, n))
    rows.append(cost_row(name, "household", "EV + HP smart", hh_smart, p_ct, fixed, n))
    rows.append(cost_row(name, "household", "EV + HP smart + battery", net, p_ct, fixed, n))
    ch0, dis0 = battery_profile(w, base, hh, p_ct)
    rows.append(cost_row(name, "base load", "with battery", base + ch0 - dis0, p_ct, fixed, n))
    hourly = pd.DataFrame({"price_eur_mwh": w.price_eur_mwh, "retail_ct": p_ct, "temp_c": w.temp_c, "base": base,
                           "ev_unmanaged": ev_u, "ev_smart": ev_s, "hp_unmanaged": hp_u, "hp_smart": hp_s,
                           "batt_charge": ch, "batt_discharge": dis}, index=w.index)
    out = pd.DataFrame(rows)
    out["battery_cycles_per_year"] = np.nan
    out.loc[out["mode"] == "EV + HP smart + battery", "battery_cycles_per_year"] = dis.sum() / hh.battery_kwh * 8760 / n
    out.loc[out["mode"] == "with battery", "battery_cycles_per_year"] = dis0.sum() / hh.battery_kwh * 8760 / n
    return out, hourly


_SHAPE = None


def _shape():
    global _SHAPE
    if _SHAPE is None:
        from .data import PROCESSED
        _SHAPE = pd.read_csv(PROCESSED / "household_shape.csv")
    return _SHAPE


def hp_q_max(df: pd.DataFrame, hh: Household, ref_dh: float) -> float:
    """One heat-pump size for all windows: oversize x peak hourly heat demand over the whole data set."""
    hd = heat_demand(df.temp_c, hh.hp, ref_dh)
    return hh.hp.oversize * float(hd.heat_kwh_th.max())


def savings_table(costs: pd.DataFrame) -> pd.DataFrame:
    """Per window: unmanaged dynamic vs fixed (shape cost) and smart vs unmanaged savings, EUR/yr."""
    rows = []
    for win, g in costs.groupby("window", sort=False):
        def get(asset, mode, col="dynamic_eur_per_year"):
            return float(g[(g.asset == asset) & (g["mode"] == mode)][col].iloc[0])
        hp_smart_mode = [m for m in g[g.asset == "heat pump"]["mode"] if m.startswith("smart")][0]
        rows.append({
            "window": win,
            "base_dynamic_minus_fixed": get("base load", "inflexible") - get("base load", "inflexible", "fixed_eur_per_year"),
            "ev_unmanaged_dynamic_minus_fixed": get("EV", "unmanaged") - get("EV", "unmanaged", "fixed_eur_per_year"),
            "ev_smart_saving": get("EV", "unmanaged") - get("EV", "smart"),
            "ev_smart_vs_fixed": get("EV", "unmanaged", "fixed_eur_per_year") - get("EV", "smart"),
            "hp_unmanaged_dynamic_minus_fixed": get("heat pump", "unmanaged") - get("heat pump", "unmanaged", "fixed_eur_per_year"),
            "hp_smart_saving": get("heat pump", "unmanaged") - get("heat pump", hp_smart_mode),
            "household_fixed": get("household", "all unmanaged", "fixed_eur_per_year"),
            "household_dynamic_unmanaged": get("household", "all unmanaged"),
            "household_dynamic_smart": get("household", "EV + HP smart"),
            "battery_saving_full_household": get("household", "EV + HP smart") - get("household", "EV + HP smart + battery"),
            "battery_saving_base_only": get("base load", "inflexible") - get("base load", "with battery"),
        })
    return pd.DataFrame(rows).round(2)
