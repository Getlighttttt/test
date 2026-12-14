# Corridor dataset inventory

**File:** `slovak_corridor.json`  
**Provenance:** `hand_crafted_synthetic` — ZSSK-shaped topology and timings; not a verbatim GTFS dump.  
**Rebuild:** `python scripts/build_dense_corridor.py`  
**Optional real feed:** `python scripts/parse_gtfs.py --gtfs-dir … --out data/slovak_corridor.json`

## Counts (day D)

| Item | Value |
| :--- | ---: |
| Stations | 11 |
| Trips / train IDs | 41 |
| Expanded direct legs | 284 |

Exact train list: `meta.train_ids` in `slovak_corridor.json`.

## Stations (corridor order)

Košice → Prešov → Poprad-Tatry → Liptovský Mikuláš → Vrútky → Žilina → Považská Bystrica → Trenčín → Trnava → Leopoldov → Bratislava

## Verification OD times kept

| Train | Key segment | Times |
| :--- | :--- | :--- |
| IC521 | Košice→Bratislava | dep 480, arr 670 |
| R801 | Košice→Žilina | dep 480, arr 600 |
| EC125 | Žilina→Bratislava | dep 605, arr 650 |
| EN477 | Žilina→Bratislava | dep 1395, arr 1530 |

## What is synthetic

All trips are authored for the assignment (timings chosen for λ trade-off, midnight crossover, and a dense morning choice set). Station names follow the real main-line corridor; schedules are not copied from an official ZSSK GTFS export.
