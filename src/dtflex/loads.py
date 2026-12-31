"""Household flexible loads: heat pump (heat demand, COP) and electric vehicle charging need."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

HEATING_BASE_C = 15.0   # ASSUMPTION: heating limit temperature for degree hours
COP_CORRECTION = 0.85   # Ruhnau et al. (2019), field-measurement correction


def cop_ashp(t_source, t_sink):
    """Air-source heat pump COP (Ruhnau, Hirth, Praktiknjo 2019, Scientific Data 6:189, eq. 4) x 0.85."""
    dt = np.asarray(t_sink, dtype=float) - np.asarray(t_source, dtype=float)
    return COP_CORRECTION * (6.08 - 0.09 * dt + 0.0005 * dt ** 2)


def sink_radiator(t_amb):
    """Radiator heating curve 40 degC - 1.0 x T_amb (Ruhnau et al. 2019, eq. 6)."""
    return 40.0 - 1.0 * np.asarray(t_amb, dtype=float)


@dataclass(frozen=True)
class HeatPump:
    space_kwh_th: float = 12000.0   # ASSUMPTION: space heat in a mean year of the reference period
    water_kwh_th: float = 2500.0    # ASSUMPTION: domestic hot water, flat over the year
    water_sink_c: float = 50.0      # Ruhnau et al. (2019)
    oversize: float = 1.2           # ASSUMPTION: thermal capacity = 1.2 x peak hourly heat demand


def heat_demand(temp: pd.Series, hp: HeatPump, ref_degree_hours_per_year: float) -> pd.DataFrame:
    """Hourly space and water heat demand [kWh_th] and COPs. Space heat scales with degree hours below 15 degC."""
    dh = (HEATING_BASE_C - temp).clip(lower=0.0)
    k = hp.space_kwh_th / ref_degree_hours_per_year
    out = pd.DataFrame(index=temp.index)
    out["space_kwh_th"] = k * dh
    out["water_kwh_th"] = hp.water_kwh_th / 8760.0
    out["cop_space"] = cop_ashp(temp, sink_radiator(temp))
    out["cop_water"] = cop_ashp(temp, hp.water_sink_c)
    out["heat_kwh_th"] = out.space_kwh_th + out.water_kwh_th
    out["elec_kwh"] = out.space_kwh_th / out.cop_space + out.water_kwh_th / out.cop_water
    out["cop"] = out.heat_kwh_th / out.elec_kwh
    return out


@dataclass(frozen=True)
class EV:
    annual_kwh: float = 2500.0   # ASSUMPTION: ~14,000 km/yr at ~18 kWh/100 km incl. charging losses
    charger_kw: float = 11.0
    arrive_hour: int = 18        # ASSUMPTION: plugged in at home 18:00-07:00 local every day
    depart_hour: int = 7
