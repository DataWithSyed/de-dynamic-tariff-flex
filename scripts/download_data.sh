#!/usr/bin/env bash
# Re-download the raw public data into data/raw (about 20 MB).
set -euo pipefail
cd "$(dirname "$0")/../data" && mkdir -p raw && cd raw
for y in 2023 2024 2025 2026; do
  s="$y-01-01"; e="$y-12-31"
  [ "$y" = 2026 ] && e="2026-10-31"
  curl -sf -m 300 -o "price_DE-LU_$y.json" "https://api.energy-charts.info/price?bzn=DE-LU&start=$s&end=$e"
done
while read -r c lat lon; do
  curl -sf -m 120 -o "temp_$c.json" "https://archive-api.open-meteo.com/v1/archive?latitude=$lat&longitude=$lon&start_date=2022-12-31&end_date=2026-10-31&hourly=temperature_2m&models=era5&timezone=UTC"
  sleep 1
done <<EOF
berlin 52.52 13.41
hamburg 53.55 9.99
munich 48.14 11.58
cologne 50.94 6.96
frankfurt 50.11 8.68
stuttgart 48.78 9.18
leipzig 51.34 12.37
hannover 52.37 9.74
EOF
curl -sf -m 600 -O https://data.open-power-system-data.org/household_data/2020-04-15/household_data_60min_singleindex.csv
echo done
