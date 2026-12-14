#!/usr/bin/env python3
"""Build an enlarged hand-crafted ZSSK-shaped corridor JSON.

Writes ``data/slovak_corridor.json``. Keeps the original verification trains
(IC521, R801, EC125, EN477, …) and adds denser morning/afternoon services so
KE→BA has multiple distinct feasible objectives.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "slovak_corridor.json"

STATIONS = [
    {"id": "KE", "name": "Košice"},
    {"id": "PO", "name": "Prešov"},
    {"id": "PP", "name": "Poprad-Tatry"},
    {"id": "LM", "name": "Liptovský Mikuláš"},
    {"id": "VR", "name": "Vrútky"},
    {"id": "ZA", "name": "Žilina"},
    {"id": "PB", "name": "Považská Bystrica"},
    {"id": "TN", "name": "Trenčín"},
    {"id": "TT", "name": "Trnava"},
    {"id": "LE", "name": "Leopoldov"},
    {"id": "BA", "name": "Bratislava"},
]

CORRIDOR = [s["name"] for s in STATIONS]


def stop(station: str, arrival: int, departure: int | None = None) -> dict:
    return {
        "station": station,
        "arrival": arrival,
        "departure": arrival if departure is None else departure,
    }


def trip(train_id: str, name: str, stops: list[dict]) -> dict:
    return {"train_id": train_id, "name": name, "day": "D", "stops": stops}


def build_trips() -> list[dict]:
    trips: list[dict] = []

    # --- Original verification trains (times preserved on key OD pairs) ---
    trips.append(
        trip(
            "IC521",
            "Direct morning IC Košice→Bratislava (slow direct)",
            [
                stop("Košice", 475, 480),
                stop("Prešov", 510, 512),
                stop("Poprad-Tatry", 555, 557),
                stop("Liptovský Mikuláš", 575, 577),
                stop("Vrútky", 600, 602),
                stop("Žilina", 615, 618),
                stop("Považská Bystrica", 632, 634),
                stop("Trenčín", 645, 647),
                stop("Trnava", 660, 662),
                stop("Leopoldov", 666, 667),
                stop("Bratislava", 670),
            ],
        )
    )
    trips.append(
        trip(
            "R801",
            "Fast morning R Košice→Žilina",
            [
                stop("Košice", 475, 480),
                stop("Prešov", 505, 507),
                stop("Poprad-Tatry", 545, 547),
                stop("Liptovský Mikuláš", 565, 567),
                stop("Vrútky", 585, 587),
                stop("Žilina", 600),
            ],
        )
    )
    trips.append(
        trip(
            "EC125",
            "Connecting EC Žilina→Bratislava (tight feasible transfer)",
            [
                stop("Žilina", 600, 605),
                stop("Považská Bystrica", 615, 617),
                stop("Trenčín", 625, 627),
                stop("Trnava", 640, 642),
                stop("Leopoldov", 646, 647),
                stop("Bratislava", 650),
            ],
        )
    )
    trips.append(
        trip(
            "R810",
            "Mid-morning R Košice→Žilina (later window)",
            [
                stop("Košice", 535, 540),
                stop("Poprad-Tatry", 600, 602),
                stop("Žilina", 655),
            ],
        )
    )
    trips.append(
        trip(
            "Os4210",
            "Regional Prešov→Poprad-Tatry",
            [
                stop("Prešov", 520, 525),
                stop("Poprad-Tatry", 575),
            ],
        )
    )
    trips.append(
        trip(
            "IC512",
            "Afternoon return Bratislava→Košice",
            [
                stop("Bratislava", 780, 785),
                stop("Trnava", 800, 802),
                stop("Trenčín", 820, 822),
                stop("Žilina", 850, 853),
                stop("Poprad-Tatry", 910, 912),
                stop("Košice", 980),
            ],
        )
    )
    trips.append(
        trip(
            "EN477",
            "Night EN Žilina→Bratislava (midnight crossover)",
            [
                stop("Žilina", 1390, 1395),
                stop("Trenčín", 1440, 1442),
                stop("Trnava", 1490, 1492),
                stop("Bratislava", 1530),
            ],
        )
    )
    trips.append(
        trip(
            "R720",
            "Evening R Trenčín→Bratislava",
            [
                stop("Trenčín", 1080, 1085),
                stop("Trnava", 1110, 1112),
                stop("Bratislava", 1135),
            ],
        )
    )
    trips.append(
        trip(
            "R845",
            "Midday R Poprad-Tatry→Bratislava (extra transfer options)",
            [
                stop("Poprad-Tatry", 600, 605),
                stop("Vrútky", 650, 652),
                stop("Žilina", 670, 673),
                stop("Trenčín", 705, 707),
                stop("Bratislava", 760),
            ],
        )
    )
    trips.append(
        trip(
            "Os4301",
            "Regional Košice→Prešov shuttle",
            [
                stop("Košice", 500, 505),
                stop("Prešov", 535),
            ],
        )
    )
    trips.append(
        trip(
            "EC130",
            "Afternoon EC Žilina→Bratislava",
            [
                stop("Žilina", 700, 705),
                stop("Trenčín", 730, 732),
                stop("Trnava", 750, 752),
                stop("Bratislava", 775),
            ],
        )
    )

    # --- New competing morning / midday services ---
    # Alternate directs (local attractors; no trivial one-leg global opt)
    trips.append(
        trip(
            "IC522",
            "Slow morning IC Košice→Bratislava",
            [
                stop("Košice", 505, 510),
                stop("Prešov", 545, 548),
                stop("Poprad-Tatry", 600, 603),
                stop("Žilina", 670, 673),
                stop("Trenčín", 705, 708),
                stop("Trnava", 725, 727),
                stop("Bratislava", 720),
            ],
        )
    )
    trips.append(
        trip(
            "IC524",
            "Semi-fast morning IC Košice→Bratislava",
            [
                stop("Košice", 488, 495),
                stop("Poprad-Tatry", 555, 557),
                stop("Žilina", 615, 618),
                stop("Trenčín", 650, 652),
                stop("Bratislava", 690),
            ],
        )
    )
    trips.append(
        trip(
            "IC526",
            "Late-window IC Košice→Bratislava",
            [
                stop("Košice", 560, 565),
                stop("Žilina", 675, 678),
                stop("Trenčín", 710, 712),
                stop("Bratislava", 760),
            ],
        )
    )

    # R802 + EC126: T=165, N=1 → f=180 (competitive 1-transfer)
    trips.append(
        trip(
            "R802",
            "Morning R Košice→Žilina (wave 2)",
            [
                stop("Košice", 485, 490),
                stop("Prešov", 515, 517),
                stop("Poprad-Tatry", 555, 557),
                stop("Vrútky", 590, 592),
                stop("Žilina", 605),
            ],
        )
    )
    trips.append(
        trip(
            "EC126",
            "EC Žilina→Bratislava after R802",
            [
                stop("Žilina", 605, 615),
                stop("Trenčín", 635, 637),
                stop("Trnava", 650, 652),
                stop("Bratislava", 655),
            ],
        )
    )
    # Rare tight best: R806 + EC129 → T=158, N=1 → f=173
    trips.append(
        trip(
            "R806",
            "Fast sparse R Košice→Žilina",
            [
                stop("Košice", 492, 498),
                stop("Poprad-Tatry", 548, 549),
                stop("Žilina", 598),
            ],
        )
    )
    trips.append(
        trip(
            "EC129",
            "Tight EC after R806",
            [
                stop("Žilina", 598, 604),
                stop("Trenčín", 624, 625),
                stop("Bratislava", 656),
            ],
        )
    )

    # R803 + EC127: T=180, N=1 → f=195
    trips.append(
        trip(
            "R803",
            "Morning R Košice→Žilina (wave 3)",
            [
                stop("Košice", 495, 500),
                stop("Poprad-Tatry", 560, 562),
                stop("Žilina", 620),
            ],
        )
    )
    trips.append(
        trip(
            "EC127",
            "EC Žilina→Bratislava after R803",
            [
                stop("Žilina", 620, 630),
                stop("Považská Bystrica", 642, 644),
                stop("Trenčín", 655, 657),
                stop("Bratislava", 680),
            ],
        )
    )

    # R804 + R860 via Poprad (1-transfer, slower): T≈205, N=1 → f≈220
    trips.append(
        trip(
            "R804",
            "Morning R Košice→Poprad-Tatry",
            [
                stop("Košice", 480, 485),
                stop("Prešov", 515, 517),
                stop("Poprad-Tatry", 560),
            ],
        )
    )
    trips.append(
        trip(
            "R860",
            "Through R Poprad-Tatry→Bratislava",
            [
                stop("Poprad-Tatry", 560, 570),
                stop("Liptovský Mikuláš", 595, 597),
                stop("Žilina", 640, 643),
                stop("Trenčín", 680, 682),
                stop("Trnava", 700, 702),
                stop("Bratislava", 690),
            ],
        )
    )

    # Two-transfer budget option: Os4310 + R820 + EC128 → higher N
    trips.append(
        trip(
            "Os4310",
            "Regional Košice→Prešov (morning)",
            [
                stop("Košice", 478, 482),
                stop("Prešov", 512),
            ],
        )
    )
    trips.append(
        trip(
            "R820",
            "R Prešov→Žilina",
            [
                stop("Prešov", 512, 520),
                stop("Poprad-Tatry", 565, 567),
                stop("Vrútky", 605, 607),
                stop("Žilina", 625),
            ],
        )
    )
    trips.append(
        trip(
            "EC128",
            "Late-morning EC Žilina→Bratislava",
            [
                stop("Žilina", 625, 635),
                stop("Trenčín", 660, 662),
                stop("Trnava", 678, 680),
                stop("Bratislava", 705),
            ],
        )
    )

    # Extra frequency waves (fill search space)
    for i, dep in enumerate((515, 530, 545, 560, 575), start=1):
        za_arr = dep + 115
        trips.append(
            trip(
                f"R81{i}",
                f"Frequency R Košice→Žilina (dep {dep})",
                [
                    stop("Košice", dep - 5, dep),
                    stop("Poprad-Tatry", dep + 60, dep + 62),
                    stop("Žilina", za_arr),
                ],
            )
        )
        ba_dep = za_arr + 10
        trips.append(
            trip(
                f"EC14{i}",
                f"Frequency EC Žilina→Bratislava (dep {ba_dep})",
                [
                    stop("Žilina", za_arr, ba_dep),
                    stop("Trenčín", ba_dep + 25, ba_dep + 27),
                    stop("Bratislava", ba_dep + 55),
                ],
            )
        )

    # Westbound shuttles / fillers
    trips.append(
        trip(
            "Os4501",
            "Shuttle Žilina→Trenčín",
            [
                stop("Žilina", 610, 615),
                stop("Považská Bystrica", 628, 630),
                stop("Trenčín", 645),
            ],
        )
    )
    trips.append(
        trip(
            "Os4502",
            "Shuttle Trenčín→Bratislava",
            [
                stop("Trenčín", 650, 655),
                stop("Trnava", 675, 677),
                stop("Leopoldov", 682, 683),
                stop("Bratislava", 700),
            ],
        )
    )
    trips.append(
        trip(
            "R870",
            "Late window R Košice→Bratislava semi-direct",
            [
                stop("Košice", 550, 555),
                stop("Žilina", 665, 668),
                stop("Trenčín", 700, 702),
                stop("Bratislava", 745),
            ],
        )
    )
    trips.append(
        trip(
            "EC131",
            "Evening EC Žilina→Bratislava",
            [
                stop("Žilina", 1200, 1205),
                stop("Trenčín", 1235, 1237),
                stop("Trnava", 1260, 1262),
                stop("Bratislava", 1285),
            ],
        )
    )
    trips.append(
        trip(
            "R730",
            "Late evening R Žilina→Bratislava",
            [
                stop("Žilina", 1320, 1325),
                stop("Trenčín", 1360, 1362),
                stop("Bratislava", 1410),
            ],
        )
    )
    trips.append(
        trip(
            "Os4600",
            "Night feeder Trenčín→Bratislava",
            [
                stop("Trenčín", 1450, 1455),
                stop("Trnava", 1495, 1497),
                stop("Bratislava", 1525),
            ],
        )
    )

    return trips


def main() -> None:
    trips = build_trips()
    train_ids = [t["train_id"] for t in trips]
    doc = {
        "meta": {
            "provenance": "hand_crafted_synthetic",
            "source": "Synthetic ZSSK-shaped corridor (Košice–Bratislava), densified",
            "note": (
                "Not a verbatim ZSSK GTFS dump. Topology and timing mimic the "
                "corridor; scripts/parse_gtfs.py can replace this file from real "
                "stops/trips/stop_times. Original verification trains IC521, R801, "
                "EC125, EN477 keep their key OD times."
            ),
            "day": "D",
            "time_unit": "minutes since 00:00 of day D",
            "stations_corridor": CORRIDOR,
            "n_trips": len(trips),
            "train_ids": train_ids,
        },
        "stations": STATIONS,
        "trips": trips,
    }
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT} ({len(STATIONS)} stations, {len(trips)} trips)")


if __name__ == "__main__":
    main()
