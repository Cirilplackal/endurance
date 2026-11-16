# Synthetic incidents

`incidents.geojson` holds 40 invented wildfire hotspots, five in each of eight fire-prone
regions: northern California, Amazon basin, Portugal, central Africa, Siberia,
south-east Australia, Kalimantan and Alberta. They are simulated data, never real fires.

Each point has `region`, `brightness_k` (kelvin), `confidence` (0-1) and `minute_of_day`
(minutes after 00:00 UTC). The backend places each one on the previous UTC day plus its
`minute_of_day`, so a refresh within one day gives the same rows.
