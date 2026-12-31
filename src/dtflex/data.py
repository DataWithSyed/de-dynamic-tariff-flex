"""Public input data: day-ahead prices, ERA5 temperatures and a measured household load shape.

Sources (see data/README.md):
* DE-LU day-ahead prices: Energy-Charts API (Fraunhofer ISE), data from Bundesnetzagentur | SMARD.de, CC BY 4.0.
* Hourly 2 m temperature: Open-Meteo historical weather API, ERA5 (Copernicus), CC BY 4.0.
* Household load shape: Open Power System Data, household_data 2020-04-15 (CoSSMic project), CC BY 4.0.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
TZ = "Europe/Berlin"
CITIES = ("berlin", "hamburg", "munich", "cologne", "frankfurt", "stuttgart", "leipzig", "hannover")
HOUSEHOLDS = ("DE_KN_residential2_grid_import", "DE_KN_residential5_grid_import")


def prices_from_energy_charts(paths) -> pd.Series:
    """Hourly DE-LU day-ahead price in EUR/MWh (UTC index). 15-minute prices are averaged to the hour."""
    parts = []
    for p in paths:
        j = json.loads(Path(p).read_text())
        s = pd.Series(j["price"], index=pd.to_datetime(j["unix_seconds"], unit="s", utc=True), dtype=float)
        parts.append(s)
    s = pd.concat(parts).sort_index()
    s = s[~s.index.duplicated()]
    if s.isna().any():
        raise ValueError("missing prices")
    h = s.resample("1h").mean()
    counts = s.resample("1h").count()
    if (counts == 0).any():
        raise ValueError(f"{int((counts == 0).sum())} hours without a price")
    return h.rename("price_eur_mwh")


def temperature_from_open_meteo(paths) -> pd.Series:
    """Hourly mean 2 m temperature [degC] over the city files (UTC index)."""
    cols = []
    for p in paths:
        j = json.loads(Path(p).read_text())
        cols.append(pd.Series(j["hourly"]["temperature_2m"], index=pd.to_datetime(j["hourly"]["time"], utc=True), dtype=float))
    df = pd.concat(cols, axis=1)
    if df.isna().any().any():
        df = df.interpolate(limit=3)
    return df.mean(axis=1).rename("temp_c")


def household_shape(path) -> pd.DataFrame:
    """Normalised load shape by month, day type and local hour from measured households (mean kW per kWh/yr).

    Cumulative meter readings [kWh] are differenced; hours with negative or implausible steps are dropped.
    """
    df = pd.read_csv(path, usecols=["utc_timestamp", *HOUSEHOLDS])
    df.index = pd.to_datetime(df.pop("utc_timestamp"), utc=True)
    shapes = []
    for c in HOUSEHOLDS:
        e = df[c].diff()
        e = e[(e >= 0) & (e < 10)]
        e = e.to_frame("kwh")
        loc = e.index.tz_convert(TZ)
        e["month"], e["weekend"], e["hour"] = loc.month, loc.dayofweek >= 5, loc.hour
        g = e.groupby(["month", "weekend", "hour"])["kwh"].mean()
        annual = (g.groupby(["month", "weekend"]).sum() / 24).mean() * 8760  # approx. kWh/yr of that household
        shapes.append(g / annual)
    return pd.concat(shapes, axis=1).mean(axis=1).rename("kw_per_kwh_a").reset_index()


def base_load(index_utc: pd.DatetimeIndex, shape: pd.DataFrame, annual_kwh: float) -> pd.Series:
    """Apply the shape to an hourly UTC index and scale to annual_kwh per 8,760 h."""
    loc = index_utc.tz_convert(TZ)
    key = pd.MultiIndex.from_arrays([loc.month, loc.dayofweek >= 5, loc.hour])
    lut = shape.set_index(["month", "weekend", "hour"])["kw_per_kwh_a"]
    v = lut.reindex(key).to_numpy()
    if np.isnan(v).any():
        raise ValueError("shape has gaps")
    s = pd.Series(v, index=index_utc)
    return s * annual_kwh / (s.mean() * 8760)


def load_processed() -> pd.DataFrame:
    """Hourly UTC frame with price_eur_mwh and temp_c from data/processed."""
    df = pd.read_csv(PROCESSED / "hourly_inputs.csv.gz", index_col=0, parse_dates=True)
    df.index = pd.to_datetime(df.index, utc=True)
    return df


def build_processed() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    price = prices_from_energy_charts(sorted(RAW.glob("price_DE-LU_*.json")))
    temp = temperature_from_open_meteo([RAW / f"temp_{c}.json" for c in CITIES])
    df = pd.concat([price, temp], axis=1, join="inner")
    df.round(4).to_csv(PROCESSED / "hourly_inputs.csv.gz")
    household_shape(RAW / "household_data_60min_singleindex.csv").to_csv(PROCESSED / "household_shape.csv", index=False)
