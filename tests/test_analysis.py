import pandas as pd
import pytest

from dtflex.analysis import WINDOWS, Household, hp_q_max, reference_degree_hours, run_window, savings_table, window_frame
from dtflex.data import PROCESSED, load_processed
from dtflex.tariff import Tariff

pytestmark = pytest.mark.skipif(not (PROCESSED / "hourly_inputs.csv.gz").exists(), reason="processed data missing")


@pytest.fixture(scope="module")
def df():
    return load_processed()


def test_windows_complete(df):
    for w in WINDOWS:
        win = window_frame(df, w)
        assert len(win) in (8760, 8784)
        assert win.price_eur_mwh.notna().all() and win.temp_c.notna().all()


def test_run_window_consistency(df):
    hh = Household()
    ref = reference_degree_hours(df)
    c, h = run_window(df, "2024", hh, Tariff(), ref, hp_q_max(df, hh, ref))
    g = c.set_index(["asset", "mode"])
    assert g.loc[("base load", "inflexible"), "kwh_per_year"] == pytest.approx(3500.0)
    assert g.loc[("EV", "smart"), "kwh_per_year"] == pytest.approx(g.loc[("EV", "unmanaged"), "kwh_per_year"])
    assert g.loc[("EV", "smart"), "dynamic_eur_per_year"] < g.loc[("EV", "unmanaged"), "dynamic_eur_per_year"]
    hp_smart = [m for a, m in g.index if a == "heat pump" and m.startswith("smart")][0]
    assert g.loc[("heat pump", hp_smart), "dynamic_eur_per_year"] < g.loc[("heat pump", "unmanaged"), "dynamic_eur_per_year"]
    assert (h.batt_discharge <= h.base + h.ev_smart + h.hp_smart + 1e-7).all()
    s = savings_table(c).iloc[0]
    assert s.household_dynamic_smart < s.household_dynamic_unmanaged
    assert s.battery_saving_full_household > 0


def test_published_results_present():
    root = PROCESSED.parents[1] / "results"
    sav = pd.read_csv(root / "savings.csv")
    assert list(sav.window.astype(str)) == list(WINDOWS)
