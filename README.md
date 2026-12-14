# Zadanie 2 — Static Train Route Optimization with Transfer Penalties

**Team:** 14 (tim14) — Galata Waqwaya Gichile, Oleksiy Orlyk, Rostyslav Matsko  
**Affiliation:** Katedra počítačov a informatiky, Technická univerzita v Košiciach  
**Contact:** galata.waqwaya.gichile@student.tuke.sk, oleksiy.orlyk@student.tuke.sk, rostyslav.matsko@student.tuke.sk  
**Course:** Moderné prístupy v optimalizácii (MPO), FEI KKUI TUKE  
**Python:** 3.12+ (standard library only — no `pip install` required)

---

## Problem (summary)

Find a feasible multi-leg train itinerary \(x = (l_1,\ldots,l_k)\) from origin \(s\) to destination \(z\) that minimises

\[
f(x) = T(x) + \lambda\, N(x), \qquad T(x)=a_k-d_1,\quad N(x)=k-1.
\]

Constraints: departure window \([t_0,t_0+H]\), valid timetable legs, station continuity, distinct consecutive trains, minimum transfer buffer \(\tau_{\min}\), and acyclicity. Evaluation is strictly \(O(k)\).

---

## Data provenance

Shipped JSON files are **hand-crafted, ZSSK-shaped synthetic** timetables (`meta.provenance = hand_crafted_synthetic`), not a verbatim ZSSK GTFS dump.

- Inventory: `data/INVENTORY.md` (11 stations, 41 trains, 284 legs)
- Rebuild: `python scripts/build_dense_corridor.py`
- Optional real feed: `python scripts/parse_gtfs.py --gtfs-dir path/to/gtfs --out data/slovak_corridor.json`

---

## Repository layout

```text
tim14_zadanie2/
├── data/
│   ├── slovak_corridor.json
│   ├── INVENTORY.md
│   └── synthetic_cases.json
├── scripts/
│   ├── build_dense_corridor.py
│   └── parse_gtfs.py
├── src/                      # model, SA, ACO, baselines
├── experiments/              # config, runner, tune, results_*.json
├── tests/
├── report/
│   ├── report_tim14_2_final.tex / .pdf
│   ├── report_tim14_2_milestone.tex / .pdf
│   ├── report_tim14_2.tex / .pdf
│   ├── build_final.ps1
│   └── build.ps1
├── main.py
├── main_experiments.py
├── main_tune.py
└── README.md
```

---

## Quick start

```bash
cd tim14_zadanie2
python -m unittest discover -s tests -v
python main.py
python main_experiments.py --out experiments/results_final.json
```

Optional tuning (primary instance only):

```bash
python main_tune.py
```

Design freeze: `experiments/config.py` / `experiments/DESIGN.md` (version `2.5-final`).  
Seeds `0…19`, eval budget `5000` per run.

---

## Final report

- PDF: `report_tim14_2_final.pdf`
- Source: `report/report_tim14_2_final.tex`
- Build: `cd report; .\build_final.ps1`
- Results: `experiments/results_final.json`, `experiments/results_tune.json`

### Headline (KE_BA_morning, 20 seeds)

| Method | Feas.% | Best \(f\) | Mean \(f\) | Std \(f\) |
| :--- | ---: | ---: | ---: | ---: |
| Constructive Walk | 100 | 167 | 168.4 | 3.35 |
| SA | 100 | 167 | 167.0 | 0.00 |
| ACO | 100 | 167 | 167.0 | 0.00 |

---

## Packaging for submission

```powershell
# from the parent of tim14_zadanie2/
Compress-Archive -Path tim14_zadanie2 -DestinationPath tim14_zadanie2_final.zip -Force
```

Or:

```bash
zip -r tim14_zadanie2_final.zip tim14_zadanie2 \
  -x "*/__pycache__/*" "*.pyc" "*/.git/*" "*/.venv/*" \
     "*/report/*.aux" "*/report/*.log" "*/report/*.out" \
     "*/report/*.toc" "*/report/*.fls" "*/report/*.fdb_latexmk"
```
