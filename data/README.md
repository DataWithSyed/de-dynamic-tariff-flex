# Data

## processed/ (included)

* `hourly_inputs.csv.gz`: hourly UTC index from 2022-12-31 23:00 to 2026-10-31 22:00.
  * `price_eur_mwh`: DE-LU day-ahead price, EUR/MWh. Energy-Charts API (https://api.energy-charts.info, endpoint `/price?bzn=DE-LU`),
    licence info returned by the API: "CC BY 4.0 (creativecommons.org/licenses/by/4.0) from Bundesnetzagentur | SMARD.de".
    From 2025-10-01 the market clears quarter-hourly; the four quarter-hour prices are averaged to the hour.
  * `temp_c`: mean of the hourly 2 m temperature at Berlin, Hamburg, Munich, Cologne, Frankfurt, Stuttgart, Leipzig and Hannover
    from the Open-Meteo historical weather API with `models=era5` (https://open-meteo.com/en/docs/historical-weather-api), CC BY 4.0.
    Contains modified Copernicus Climate Change Service information. Unweighted mean of eight cities (proxy for a national value).
* `household_shape.csv`: mean load by month, weekday/weekend and local hour, normalised per kWh/yr, from the columns
  `DE_KN_residential2_grid_import` and `DE_KN_residential5_grid_import` (cumulative kWh, differenced) of
  Open Power System Data, Data Package Household Data, version 2020-04-15, https://doi.org/10.25832/household_data/2020-04-15, CC BY 4.0.
  Both households have no PV, heat pump or EV in the data set.

## raw/ (not committed)

The Energy-Charts API answered HTTP 504 on 2026-12-31 when this repository was built, so the yearly price files were taken
from an earlier download of the same API endpoint (same licence field). The analysis checks that every hour has a price.

`scripts/download_data.sh` downloads the raw files again.
