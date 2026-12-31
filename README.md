# Dynamic electricity tariffs in Germany: what do an EV, a heat pump and a home battery save?

Since 2025 every German electricity supplier must offer a dynamic tariff that passes the hourly day-ahead price
through to households. This repository asks, on real market data for 2023 to October 2026: how much does a
household with an electric car and an air-source heat pump gain or lose on such a tariff, how much of that depends on
actually shifting load, and does a 10 kWh home battery pay for itself on price arbitrage alone?

It is a transparent **paper model**: hourly DE-LU day-ahead prices, ERA5 temperatures and a measured household
load shape, simple and tested dispatch rules, and every assumption written down. It is not advice on any real tariff.

![Savings and bills per window](figures/savings_by_window.png)

## Key results

Four 12-month windows (local time): calendar 2023, 2024, 2025 and the latest 12 months with data, Nov 2025 - Oct 2026.
All values EUR per year incl. 19 % VAT, 2026 non-energy price components held constant (see assumptions).

| Window | EV: smart vs unmanaged | Heat pump, 10 kWh_th store: smart vs unmanaged | Household bill, shape-neutral fixed | dynamic, unmanaged | dynamic, smart EV + HP | 10 kWh battery on top |
|---|---:|---:|---:|---:|---:|---:|
| 2023 | 149 | 96 | 3,441 | 3,618 | 3,373 | 119 |
| 2024 | 146 | 95 | 3,189 | 3,347 | 3,106 | 135 |
| 2025 | 143 | 128 | 3,535 | 3,757 | 3,487 | 183 |
| Nov25-Oct26 | 137 | 139 | 3,869 | 3,970 | 3,694 | 247 |

Household = 3,500 kWh base load + EV 2,500 kWh/yr + heat pump for 12,000 kWh_th space heat and 2,500 kWh_th hot water
(4,400 to 5,200 kWh electricity, depending on the weather of the window). Source tables: [results/savings.csv](results/savings.csv), [results/annual_costs.csv](results/annual_costs.csv),
[results/sensitivities.csv](results/sensitivities.csv).

1. **A dynamic tariff without flexibility costs money.** Against a fixed price equal to the window's average day-ahead
   price (same margin, no risk premium), the unmanaged household pays 101 to 222 EUR/yr more: EV charging from 18:00
   lands in the evening peak (+85 to +106 EUR/yr) and heat-pump demand is winter- and evening-weighted (-9 to +98 EUR/yr).
   The measured base-load shape alone costs only 5 to 21 EUR/yr more.
2. **Shifting the EV and the heat pump turns that into a gain of 48 to 175 EUR/yr** versus the shape-neutral fixed
   price (smart EV + HP vs unmanaged: 242 to 276 EUR/yr). Smart EV charging saves 137 to 149 EUR/yr; most of this is
   avoiding the evening peak, so it is the most reliable lever. With the car plugged in 24 h the saving grows from 137 to 221
   EUR/yr in the latest window (midday solar hours), but falls to 110 EUR/yr in 2023.
3. **Heat-pump flexibility grows with storage and with price volatility**: 63 to 91 EUR/yr with a 5 kWh_th store,
   96 to 139 with 10 kWh_th, 153 to 237 with 40 kWh_th (a rough proxy for using building mass). The value rose in 2025-26
   as daily spreads widened (mean daily max-min 98 EUR/MWh in 2023, 144 in Nov25-Oct26).
4. **A home battery on arbitrage alone does not pay back at today's prices (upper-bound estimate).** A 10 kWh / 5 kW
   battery behind the meter (grid charging, no export, 90 % round trip) saves 119 to 247 EUR/yr on top of smart EV + HP,
   because every charged kWh carries the full ~19 ct/kWh of network charges, levies and tax plus VAT. Over 15 years at 5 %
   this justifies at most 1,236 to 2,564 EUR of installed cost (124 to 256 EUR/kWh), before degradation, with perfect
   knowledge of the household's own load. Batteries are usually bought together with PV, which this model does not include.

Example week (January 2025): the optimiser moves EV charging into the night trough and pre-heats the store before the
price peaks.

![Example week](figures/example_week.png)

![Heat-pump store sensitivity](figures/hp_store_sensitivity.png)

## Method

* **Prices**: hourly DE-LU day-ahead price. From 1 October 2025 the day-ahead market clears in 15-minute products; these
  are averaged to the hour, so the extra value of quarter-hour flexibility is not counted (conservative).
* **Retail dynamic price** per hour = (day-ahead + supplier margin 2.0 ct/kWh + non-energy components 15.902 ct/kWh) x 1.19.
  Components (BDEW-Strompreisanalyse, Oktober 2026, average 2026 household): network charge 9.24, electricity tax 2.050,
  concession fee 1.666, surcharge for special network use 1.559, offshore network levy 0.941, CHP levy 0.446 ct/kWh.
* **Shape-neutral fixed tariff** = same formula with the window's time-average day-ahead price. It isolates the effect of
  *when* electricity is used; real fixed offers also contain hedging and risk premiums and are set in advance.
* **Decision timing**: day-ahead prices for day D are known from about 12:45 on D-1, so each EV session (18:00 to 07:00)
  and each calendar day (heat pump, battery) is optimised with known prices. Heat demand and household load are also taken
  as known within the day (optimistic).
* **EV**: 2,500 kWh/yr, the same energy every day, plugged in 18:00-07:00, 11 kW. Unmanaged = full power from plug-in;
  smart = cheapest hours of the session (exact optimum for one energy need with a power limit).
* **Heat pump**: space heat proportional to degree hours below 15 degC of the mean ERA5 temperature of eight large German
  cities, scaled to 12,000 kWh_th in a mean 2023-2025 year (so colder years need more); hot water flat. COP from the
  When2Heat air-source regression COP = 6.08 - 0.09 dT + 0.0005 dT^2 with the radiator heating curve 40 degC - T_amb
  (50 degC for hot water) and the 0.85 field correction (Ruhnau, Hirth and Praktiknjo 2019). Thermal capacity 1.2 x peak
  hourly heat demand (7.8 kW_th). Smart = daily LP (HiGHS via SciPy) with a lossless store that starts and ends the day half
  full. Shifting heat also shifts it to hours with a different COP, so the electricity use changes slightly (about -1 %).
* **Battery**: daily LP on the retail price, charge and discharge efficiency 95 % each, discharge limited to the
  household's load at that hour (no export), state of charge half full at midnight.
* **Base load**: 3,500 kWh/yr with the mean shape (month x weekday/weekend x hour) of two measured households without PV,
  heat pump or EV in the Open Power System Data household data set (2015-2019).

## How to run

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q                    # 12 tests
bash scripts/download_data.sh          # optional: re-download raw data (about 20 MB)
python -c "import sys; sys.path.insert(0, 'src'); from dtflex.data import build_processed; build_processed()"
python scripts/run_analysis.py         # about 1.5 min; writes results/ and figures/
```

The processed hourly inputs are included in data/processed, so the analysis runs without downloading anything.

## Assumptions (all illustrative, change them in the code)

| Item | Value | Where |
|---|---|---|
| Supplier margin on a dynamic tariff | 2.0 ct/kWh net (0 and 4 ct tested for the battery) | tariff.py |
| Non-energy components | 2026 averages, held constant for 2023-2026 | tariff.py |
| Base load | 3,500 kWh/yr, measured shape from 2 households (proxy) | analysis.py, data.py |
| EV | 2,500 kWh/yr, 18:00-07:00 every day, 11 kW (3.7 kW and 24 h tested) | loads.py |
| Heat pump | 12,000 kWh_th space + 2,500 kWh_th water, radiators, 15 degC heating limit | loads.py |
| Thermal store | 10 kWh_th, lossless (0-40 kWh_th tested) | analysis.py |
| Battery | 10 kWh / 5 kW, 95 % per direction (5 and 15 kWh tested) | analysis.py |
| Battery finance | 15 years, 5 % | scripts/run_analysis.py |

## Limitations

* Paper model with perfect knowledge of load and heat demand within the day: savings are upper bounds for a real controller.
* Non-energy components are 2026 values for every window; the actual 2023-2025 bills differed (for example, network
  charges were higher in 2024 and the transmission subsidy lowered them in 2026). This affects absolute bills and the
  battery, not the EV or heat-pump shifting savings, which depend only on the day-ahead price path and VAT.
* No PV, no time-variable network charges under section 14a EnWG (module 3), no intraday market, no comfort limits beyond
  the store, no battery degradation or standby losses, no metering costs of a smart meter.
* The heat model is a degree-hour proxy with a national mean temperature, not a building simulation; the base-load shape
  comes from two households in one town.
* Fixed-tariff comparison is shape-neutral; it says nothing about whether any real fixed offer was cheaper.

## Data and licences

| Data | Source | Licence |
|---|---|---|
| DE-LU day-ahead prices 2023-2026 | Energy-Charts API, Fraunhofer ISE; data Bundesnetzagentur / SMARD.de | CC BY 4.0 |
| Hourly 2 m temperature, 8 cities | Open-Meteo historical weather API, ERA5 (Copernicus Climate Change Service) | CC BY 4.0 |
| Household load shape | Open Power System Data, Household Data 2020-04-15 (CoSSMic) | CC BY 4.0 |
| Price components 2026 | BDEW-Strompreisanalyse Oktober 2026 (values cited, no data redistributed) | - |
| COP regression and heating curve | Ruhnau, O., Hirth, L., Praktiknjo, A. (2019): Time series of heat demand and heat pump efficiency for energy system modeling. Scientific Data 6, 189. doi:10.1038/s41597-019-0199-y | CC BY 4.0 |

Contains modified Copernicus Climate Change Service information. Details in [data/README.md](data/README.md).

## Licence

Code: MIT (see LICENSE). Data files keep their original licences listed above.
