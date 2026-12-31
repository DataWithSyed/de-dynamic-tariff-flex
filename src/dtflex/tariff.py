"""Retail tariff construction.

Non-energy components for a German household (3,500 kWh/yr), average 2026 per BDEW-Strompreisanalyse
Oktober 2026 (Datenstand 10/2026), ct/kWh net of VAT. They are held constant in every analysis window so that
only the wholesale price path differs between years (assumption).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

COMPONENTS_CT = {
    "network_charge": 9.24,
    "electricity_tax": 2.050,
    "concession_fee": 1.666,
    "special_network_use_surcharge": 1.559,   # Aufschlag fuer besondere Netznutzung (formerly 19 StromNEV levy)
    "offshore_network_levy": 0.941,
    "chp_levy": 0.446,                        # KWKG-Umlage
}
VAT = 0.19


@dataclass(frozen=True)
class Tariff:
    margin_ct: float = 2.0       # ASSUMPTION: supplier margin on top of the day-ahead price, ct/kWh net
    vat: float = VAT

    @property
    def adders_ct(self) -> float:
        return sum(COMPONENTS_CT.values())

    def dynamic_ct(self, price_eur_mwh: pd.Series) -> pd.Series:
        """Gross hourly price in ct/kWh: (day-ahead + margin + components) x (1 + VAT)."""
        return (price_eur_mwh / 10.0 + self.margin_ct + self.adders_ct) * (1 + self.vat)

    def fixed_ct(self, price_eur_mwh: pd.Series) -> float:
        """Shape-neutral fixed price: the window's time-average day-ahead price passed through (no hedge premium)."""
        return float((price_eur_mwh.mean() / 10.0 + self.margin_ct + self.adders_ct) * (1 + self.vat))
