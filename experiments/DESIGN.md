# Experiment design

**Version:** `2.5-final`  
**Date:** 2026-12-05  
**Status:** FROZEN

Machine-readable twin: `experiments/config.py` → `DEFAULT_CONFIG`.

Corridor rebuild: `python scripts/build_dense_corridor.py` → `data/slovak_corridor.json`.

Operators: SA uses adaptive neighborhoods + guided rebuild (hard \(\tau_{\min}\) only).  
ACO visibility uses wait, travel, and corridor progress toward \(z\).

Tuning: `python main_tune.py` → `experiments/results_tune.json` (primary only).  
Final table: `python main_experiments.py` → `experiments/results_final.json`.

---

## Instances

| ID | Origin → Destination | \(t_0\) | \(H\) | \(\tau_{\min}\) | \(\lambda\) | Role |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| `KE_BA_morning` | Košice → Bratislava | 480 | 120 | 5 | 15 | Primary |
| `ZA_BA_midnight` | Žilina → Bratislava | 1380 | 60 | 5 | 15 | Secondary |

Unreachable / infeasible-audit scenarios stay in `main.py` only.

---

## Methods

1. Constructive Randomized Walk  
2. Simulated Annealing (SA)  
3. Ant Colony Optimization (ACO)

---

## Protocol

| Rule | Value |
| :--- | :--- |
| Eval budget | 5000 `evaluate_candidate` calls per run |
| Wall-clock cap | disabled (`0`) |
| Runs / seeds | 20 runs, seeds `0 … 19` |
| Metrics | best / mean / std \(f\), feasibility rate, mean time, mean evals |

---

## Algorithm parameters (locked)

**SA:** \(T_0=50\), \(\alpha=0.95\), \(L=100\), \(T_{\min}=10^{-3}\)  
(grid tied on primary; defaults retained)

**ACO:** \(m=10\), \(\alpha=0.5\), \(\beta=1\), \(\rho=0.05\), \(\gamma=30\), \(\tau_0=1\)

## Phase 4 headline (20 seeds, budget 5000)

**KE_BA_morning**

| Method | Feas.% | Best \(f\) | Mean \(f\) | Std \(f\) |
| :--- | ---: | ---: | ---: | ---: |
| Constructive Walk | 100 | 167 | 168.4 | 3.35 |
| SA | 100 | 167 | 167.0 | 0.00 |
| ACO | 100 | 167 | 167.0 | 0.00 |

**ZA_BA_midnight:** all methods 100% feasible, best = mean \(f=135\), std \(=0\).
