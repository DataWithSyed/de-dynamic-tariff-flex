import itertools
import json

import numpy as np
import pandas as pd
import pytest

from dtflex.data import base_load, prices_from_energy_charts
from dtflex.loads import cop_ashp, sink_radiator
from dtflex.optim import battery_day, ev_smart, ev_unmanaged, hp_tank_day
from dtflex.tariff import COMPONENTS_CT, Tariff


def test_ev_smart_matches_brute_force():
    rng = np.random.default_rng(1)
    p = rng.normal(100, 40, 8)
    x = ev_smart(p, 20.0, 11.0)
    assert x.sum() == pytest.approx(20.0) and x.max() <= 11.0 + 1e-12
    top2 = np.argsort(p)[:2]
    assert (x * p).sum() == pytest.approx(11 * p[top2[0]] + 9 * p[top2[1]])
    # brute force over a 1-kWh grid of allocations to any two hours
    best = min(a * p[i] + (20 - a) * p[j] for i, j in itertools.permutations(range(8), 2) for a in range(9, 12))
    assert (x * p).sum() <= best + 1e-9


def test_ev_limits():
    assert ev_unmanaged(5, 12.0, 11.0).tolist() == [11.0, 1.0, 0.0, 0.0, 0.0]
    with pytest.raises(ValueError):
        ev_smart(np.ones(2), 30.0, 11.0)
    with pytest.raises(ValueError):
        ev_unmanaged(2, 30.0, 11.0)


def test_hp_store_properties():
    rng = np.random.default_rng(2)
    p = rng.normal(30, 8, 24)
    heat = rng.uniform(0.5, 3.0, 24)
    cop = rng.uniform(2.5, 3.5, 24)
    assert np.allclose(hp_tank_day(p, heat, cop, 5.0, 0.0), heat)
    q = hp_tank_day(p, heat, cop, 5.0, 10.0)
    assert q.sum() == pytest.approx(heat.sum(), rel=1e-7)      # cyclic store: same heat
    assert q.max() <= 5.0 + 1e-7 and q.min() >= -1e-9
    level = 5.0 + np.cumsum(q - heat)
    assert level.min() >= -1e-6 and level.max() <= 10.0 + 1e-6
    assert (q * p / cop).sum() <= (heat * p / cop).sum() + 1e-9


def test_battery_no_export_and_saves():
    rng = np.random.default_rng(3)
    p = np.r_[np.full(12, 20.0), np.full(12, 40.0)]
    load = rng.uniform(0.2, 1.5, 24)
    ch, dis = battery_day(p, load, 10.0, 5.0)
    assert (dis <= load + 1e-9).all()
    assert ((load + ch - dis) * p).sum() < (load * p).sum()
    flat_ch, flat_dis = battery_day(np.full(24, 30.0), load, 10.0, 5.0)
    assert flat_dis.sum() == pytest.approx(0.0, abs=1e-7) and flat_ch.sum() == pytest.approx(0.0, abs=1e-7)


def test_battery_unprofitable_when_spread_below_losses():
    p = np.r_[np.full(12, 30.0), np.full(12, 32.0)]    # 6.7 % spread < 1/0.9025 - 1 = 10.8 % losses
    ch, dis = battery_day(p, np.ones(24), 10.0, 5.0)
    assert dis.sum() == pytest.approx(0.0, abs=1e-7)


def test_tariff():
    t = Tariff(margin_ct=2.0)
    assert t.adders_ct == pytest.approx(sum(COMPONENTS_CT.values())) == pytest.approx(15.902)
    p = pd.Series([100.0, -50.0])
    assert t.dynamic_ct(p).tolist() == pytest.approx([(10 + 2 + 15.902) * 1.19, (-5 + 2 + 15.902) * 1.19])
    assert t.fixed_ct(p) == pytest.approx((2.5 + 2 + 15.902) * 1.19)


def test_cop_curve():
    assert sink_radiator(7.0) == pytest.approx(33.0)
    assert cop_ashp(7.0, 33.0) == pytest.approx(0.85 * (6.08 - 0.09 * 26 + 0.0005 * 26 ** 2))
    assert cop_ashp(-10, 50) < cop_ashp(10, 30)


def test_prices_quarter_hours_averaged(tmp_path):
    t0 = 1_700_000_000 - 1_700_000_000 % 3600
    j = {"unix_seconds": [t0 + 900 * i for i in range(8)], "price": [0, 10, 20, 30, 40, 40, 40, 40]}
    f = tmp_path / "p.json"
    f.write_text(json.dumps(j))
    s = prices_from_energy_charts([f])
    assert s.tolist() == [15.0, 40.0]


def test_base_load_scaling():
    shape = pd.DataFrame([(m, w, h, 1.0 + h) for m in range(1, 13) for w in (False, True) for h in range(24)],
                         columns=["month", "weekend", "hour", "kw_per_kwh_a"])
    idx = pd.date_range("2024-01-01", periods=8784, freq="h", tz="UTC")
    s = base_load(idx, shape, 3500.0)
    assert s.sum() == pytest.approx(3500.0 * 8784 / 8760)
