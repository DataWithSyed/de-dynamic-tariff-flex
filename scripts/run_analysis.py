"""Run every window and sensitivity; write results/*.csv and figures/*.png."""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dtflex.analysis import WINDOWS, Household, ev_profiles, hp_profiles, hp_q_max, reference_degree_hours, run_window, savings_table, window_frame  # noqa: E402
from dtflex.data import load_processed  # noqa: E402
from dtflex.loads import heat_demand  # noqa: E402
from dtflex.tariff import Tariff  # noqa: E402

RES = ROOT / "results"
FIG = ROOT / "figures"


def annuity_factor(rate: float, years: int) -> float:
    return (1 - (1 + rate) ** -years) / rate


def main() -> None:
    RES.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    df = load_processed()
    hh, tariff = Household(), Tariff()
    ref = reference_degree_hours(df)
    q_max = hp_q_max(df, hh, ref)
    costs, hourly = [], {}
    for w in WINDOWS:
        c, h = run_window(df, w, hh, tariff, ref, q_max)
        costs.append(c)
        hourly[w] = h
    costs = pd.concat(costs, ignore_index=True)
    costs.round(3).to_csv(RES / "annual_costs.csv", index=False)
    sav = savings_table(costs)
    af = annuity_factor(0.05, 15)
    sav["battery_breakeven_capex_eur"] = (sav.battery_saving_full_household * af).round(0)
    sav.to_csv(RES / "savings.csv", index=False)

    # sensitivities (smart-vs-unmanaged savings, EUR/yr)
    sens = []
    for w in WINDOWS:
        win = window_frame(df, w)
        p_ct = tariff.dynamic_ct(win.price_eur_mwh).to_numpy()
        hd = heat_demand(win.temp_c, hh.hp, ref)
        scale = 8760 / len(win)
        for store in (0, 5, 10, 20, 40):
            u, s = hp_profiles(win, hd, q_max, store, p_ct)
            sens.append({"window": w, "case": f"HP store {store} kWh_th", "saving_eur_per_year": (u - s) @ p_ct / 100 * scale})
        for label, ev, always in (("EV 11 kW overnight", hh.ev, False), ("EV 3.7 kW overnight", replace(hh.ev, charger_kw=3.7), False),
                                  ("EV 11 kW plugged 24 h", hh.ev, True)):
            u, s = ev_profiles(win, ev, always)
            sens.append({"window": w, "case": label, "saving_eur_per_year": (u - s) @ p_ct / 100 * scale})
        for margin in (0.0, 2.0, 4.0):
            t2 = Tariff(margin_ct=margin)
            c, _ = run_window(df, w, hh, t2, ref, q_max)
            g = c.set_index("mode")
            sens.append({"window": w, "case": f"battery saving, margin {margin:g} ct",
                         "saving_eur_per_year": g.loc["EV + HP smart", "dynamic_eur_per_year"] - g.loc["EV + HP smart + battery", "dynamic_eur_per_year"]})
        for kwh, kw in ((5.0, 2.5), (15.0, 7.5)):
            c, _ = run_window(df, w, replace(hh, battery_kwh=kwh, battery_kw=kw), tariff, ref, q_max)
            g = c.set_index("mode")
            sens.append({"window": w, "case": f"battery {kwh:g} kWh / {kw:g} kW saving",
                         "saving_eur_per_year": g.loc["EV + HP smart", "dynamic_eur_per_year"] - g.loc["EV + HP smart + battery", "dynamic_eur_per_year"]})
    sens = pd.DataFrame(sens)
    sens["saving_eur_per_year"] = sens.saving_eur_per_year.round(2)
    sens.to_csv(RES / "sensitivities.csv", index=False)

    price_stats = []
    for w in WINDOWS:
        win = window_frame(df, w)
        p = win.price_eur_mwh
        daily = win.groupby("local_date").price_eur_mwh.agg(lambda x: x.max() - x.min())
        price_stats.append({"window": w, "mean_eur_mwh": p.mean(), "negative_hours": int((p < 0).sum()),
                            "mean_daily_spread_eur_mwh": daily.mean(), "hours": len(win)})
    pd.DataFrame(price_stats).round(2).to_csv(RES / "price_stats.csv", index=False)
    plots(costs, sav, sens, hourly)
    print(sav.to_string())


def plots(costs, sav, sens, hourly) -> None:
    wins = list(WINDOWS)
    x = np.arange(len(wins))
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.6))
    series = [("EV smart vs unmanaged", sav.ev_smart_saving), ("Heat pump smart (10 kWh_th store) vs unmanaged", sav.hp_smart_saving),
              ("10 kWh battery (after smart EV + HP)", sav.battery_saving_full_household)]
    for i, (lab, v) in enumerate(series):
        ax[0].bar(x + (i - 1) * 0.27, v, 0.27, label=lab)
    ax[0].set_xticks(x, wins)
    ax[0].set_ylabel("EUR per year (gross, incl. VAT)")
    ax[0].set_title("Savings from flexibility under a dynamic tariff")
    ax[0].legend(fontsize=8)
    ax[0].grid(axis="y", alpha=0.3)
    h = sav.set_index("window")
    ax[1].bar(x - 0.27, h.household_fixed, 0.27, label="shape-neutral fixed tariff, unmanaged")
    ax[1].bar(x, h.household_dynamic_unmanaged, 0.27, label="dynamic, unmanaged")
    ax[1].bar(x + 0.27, h.household_dynamic_smart, 0.27, label="dynamic, smart EV + HP")
    ax[1].set_xticks(x, wins)
    ax[1].set_ylim(0, h[["household_fixed", "household_dynamic_unmanaged"]].to_numpy().max() * 1.15)
    ax[1].set_title("Household bill: 3,500 kWh base + EV + heat pump")
    ax[1].legend(fontsize=8)
    ax[1].grid(axis="y", alpha=0.3)
    fig.suptitle("DE-LU day-ahead prices (Energy-Charts / SMARD, CC BY 4.0); 2026 non-energy components (BDEW 10/2026); paper model", fontsize=9)
    fig.tight_layout()
    fig.savefig(FIG / "savings_by_window.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    hp = sens[sens.case.str.startswith("HP store")].copy()
    hp["store"] = hp.case.str.extract(r"(\d+)").astype(float)
    for w, g in hp.groupby("window", sort=False):
        ax.plot(g.store, g.saving_eur_per_year, marker="o", label=w)
    ax.set_xlabel("buffer store, kWh_th")
    ax.set_ylabel("saving vs unmanaged, EUR/yr")
    ax.set_title("Heat-pump saving vs thermal store size")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "hp_store_sensitivity.png", dpi=130)
    plt.close(fig)

    h = hourly["2025"]
    loc = h.index.tz_convert("Europe/Berlin")
    sel = (loc >= pd.Timestamp("2025-01-13", tz="Europe/Berlin")) & (loc < pd.Timestamp("2025-01-20", tz="Europe/Berlin"))
    hw = h[sel]
    fig, ax = plt.subplots(2, 1, figsize=(12, 6), sharex=True)
    ax[0].plot(loc[sel], hw.retail_ct, color="k")
    ax[0].set_ylabel("dynamic price, ct/kWh")
    ax[0].set_title("Example week 13-19 Jan 2025: retail dynamic price and loads")
    ax[1].plot(loc[sel], hw.hp_unmanaged + hw.ev_unmanaged, label="EV + HP unmanaged", alpha=0.8)
    ax[1].plot(loc[sel], hw.hp_smart + hw.ev_smart, label="EV + HP smart", alpha=0.8)
    ax[1].set_ylabel("kWh per hour")
    ax[1].legend()
    for a in ax:
        a.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "example_week.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    main()
