"""The stations the benchmark scores at, and what each one's Google basin is derived from.

One entry per station. `basis` says which reference point decides the basin
(`scripts/basins.py`, docs/decisions/0006):

- "framework": the framework triggers on Google basins, so its own basin ids are used as they
  are (Nigeria's ten Benue gauges; the Google leg of the Somalia mechanism).
- "cell": the framework's series is a GloFAS cell; the basin is the one that cell falls in,
  checked by drainage area.
- "gauge": there is no model cell (the trigger is a gauge, or the station is one the benchmark
  added as an observed record); the basin is the one the gauge falls in, checked against the
  GloFAS upstream area beside the gauge.

`recorded` lists basin ids written down elsewhere for the station (a spoke repository, a
notebook). For "framework" stations the first one is the basin used. For the others they are
compared with the rule's choice and scored beside it, so a published number can still be
reproduced on the basin it was computed on.

Sources, read on 4 Nov 2026 unless a line says otherwise:

- Nigeria: `ds-aa-nga-flooding` `src/constants.py`, ACTION_GAUGE_THRESHOLDS (ten GRRR gauges)
- Somalia: `ds-aa-som-floods` `src/constants.py`, STATIONS and SEASONS (checked 3 Dec 2026:
  Gu is March to May, Deyr October to December; Dollow's basin is the Juba main stem since
  15 Sep 2026)
- Nepal: `ds-aa-npl-flooding` `src/constants.py` (station point and `grrr_gauge_id`)
- Chad: `pa-aa-tcd-flooding` `src/constants.py` (GloFAS cell at N'Djamena)
- Bangladesh: `pa-aa-bgd-flooding` `src/bgd.yaml` (GloFAS reporting points)
- Uganda: `ds-aa-uga-flooding` `src/constants.py` (G5196)
- Niger: Niamey, GRDC station 1234150
- Nigeria GRDC stations: `ds-aa-nga-flooding`, branch `feat/niger-benue-multistate-monitoring`,
  `exploration/2026/08_grdc_gauge_compare.ipynb` (the notebook's station-to-basin mapping);
  coordinates are read from the GRDC file itself by `map_stations.py`
- GloFAS cells: `fetch_glofas_recent.POINTS`, each the cell whose values equal the spoke's own
  series (`scripts/glofas_mirror_check.py` holds the equality test)

Season months are the framework's own window where it states one, else the flood season its
KB page describes. They are used by the proxy check.
"""

from __future__ import annotations

from dataclasses import dataclass, field

AUG_NOV = (8, 9, 10, 11)
JUN_SEP = (6, 7, 8, 9)
GU = (3, 4, 5)
DEYR = (10, 11, 12)
OCT_DEC = (10, 11, 12)


@dataclass(frozen=True)
class Station:
    name: str
    framework: str
    iso3: str
    basis: str  # "framework" | "cell" | "gauge"
    seasons: dict[str, tuple[int, ...]]  # season label ("" when there is one) -> months
    gauge: tuple[float, float] | None = None  # lat, lon of the physical gauge
    gauge_source: str = ""
    cell: tuple[float, float] | None = (
        None  # centre of the GloFAS cell the framework's series is from
    )
    grdc_id: int | None = None  # gauge coordinates come from the GRDC file
    swalim: str | None = None  # gauge coordinates come from the SWALIM station file, by this name
    recorded: tuple[tuple[str, str], ...] = field(
        default_factory=tuple
    )  # (hybas id, who recorded it)

    def __post_init__(self):
        if self.basis not in ("framework", "cell", "gauge"):
            raise ValueError(f"{self.name}: unknown basis {self.basis!r}")
        if self.basis == "framework" and not self.recorded:
            raise ValueError(
                f"{self.name}: a framework basin needs the framework's id in `recorded`"
            )
        if self.basis == "cell" and self.cell is None:
            raise ValueError(f"{self.name}: basis 'cell' needs the cell")
        if self.basis == "gauge" and not (self.gauge or self.grdc_id or self.swalim):
            raise ValueError(f"{self.name}: basis 'gauge' needs a gauge location")


NGA_ACTION = {  # the endorsed 2026 action trigger's ten gauges
    "hybas_1120842990": "",
    "hybas_1120843610": "",
    "hybas_1120845060": "",
    "hybas_1120849600": "",
    "hybas_1120848550": "",
    "hybas_1121970280": "",
    "hybas_1120842550": "Wuroboki",  # quality-verified gauge, the 2025 single station
    "hybas_1120840700": "",
    "hybas_1120840560": "",
    "hybas_1120840690": "tributary outlier",
}

SOM = {  # station: (Google basin in the spoke's constants, GloFAS v5 trigger cell, SWALIM name)
    "Dollow": ("hybas_1121039440", (4.175, 42.075), "dollow"),
    "Luuq": ("hybas_1122050700", (3.725, 42.525), "luuq"),
    "Bardheere": ("hybas_1121087010", (2.325, 42.225), "bardheere"),
    "Bualle": ("hybas_1121116000", (1.225, 42.575), "bualle"),
    "Belet Weyne": ("hybas_1121024250", (4.725, 45.225), "belet weyne"),
    "Bulo Burti": ("hybas_1121049060", (3.825, 45.575), "bulo burti"),
    "Jowhar": ("hybas_1122059030", (2.775, 45.525), "jowhar"),
}

NOTEBOOK = "Nigeria spoke notebook 08"
NGA_GRDC = [  # (GRDC id, station, basins the notebook used)
    (1835020, "Makurdi", (("hybas_1120911340", NOTEBOOK),)),
    (1835025, "Umaisha", (("hybas_1120904190", NOTEBOOK),)),
    (1834101, "Lokoja", (("hybas_1120908000", NOTEBOOK),)),
    (1834010, "Kende", (("hybas_1120750570", NOTEBOOK),)),
    (1834110, "Yidere Bode", (("hybas_1120755820", NOTEBOOK),)),
    (
        1835010,
        "Wuroboki",
        (
            ("hybas_1120842550", NOTEBOOK + " (the 2025 trigger gauge)"),
            ("hybas_1121971560", NOTEBOOK + " (second candidate)"),
        ),
    ),
    (1835900, "Ibi", (("hybas_1120887720", NOTEBOOK),)),
    (1834015, "Baro", (("hybas_1120870480", NOTEBOOK),)),
    (1834020, "Onitsha", (("hybas_1120975380", NOTEBOOK + ", marked not checked"),)),
]

STATIONS: list[Station] = []
for _gid, _label in NGA_ACTION.items():
    _nm = f"NGA {_gid.replace('hybas_', '')}" + (f" ({_label})" if _label else "")
    STATIONS.append(
        Station(
            _nm,
            "Nigeria 2026 action",
            "NGA",
            "framework",
            {"": AUG_NOV},
            recorded=((_gid, "framework constants"),),
        )
    )
for _nm, (_gid, _cell, _sw) in SOM.items():
    STATIONS.append(
        Station(
            _nm,
            "Somalia",
            "SOM",
            "framework",
            {"Gu": GU, "Deyr": DEYR},
            cell=_cell,
            swalim=_sw,
            recorded=((_gid, "spoke constants"),),
        )
    )
STATIONS += [
    Station(
        "Chatara (Koshi)",
        "Nepal 2025 readiness",
        "NPL",
        "cell",
        {"": JUN_SEP},
        gauge=(26.867, 87.160),
        gauge_source="spoke constants, station point",
        cell=(26.825, 87.125),
        recorded=(("hybas_4120864110", "spoke constants"),),
    ),
    Station(
        "Chisapani (Karnali)",
        "Nepal, out of 2025 scope",
        "NPL",
        "gauge",
        {"": JUN_SEP},
        gauge=(28.64, 81.29),
        gauge_source="DHM station location",
        recorded=(("hybas_4121455820", "spoke constants"),),
    ),
    Station(
        "N'Djamena (Chari)",
        "Chad 2025",
        "TCD",
        "cell",
        {"": AUG_NOV},
        cell=(12.125, 15.025),
    ),
    Station(
        "Bahadurabad (Jamuna)",
        "Bangladesh 2025",
        "BGD",
        "cell",
        {"": JUN_SEP},
        gauge=(25.15, 89.65),
        gauge_source="spoke configuration, reporting point",
        cell=(25.175, 89.675),
    ),
    Station(
        "Mawa (Padma)",
        "Bangladesh 2025 action",
        "BGD",
        "gauge",
        {"": JUN_SEP},
        gauge=(23.472, 90.257),
        gauge_source="spoke configuration, reporting point",
    ),
    Station(
        "Niamey (Niger)",
        "Niger 2025",
        "NER",
        "gauge",
        {"local flood": (8, 9), "Guinean flood": (12, 1, 2)},
        gauge=(13.517, 2.083),
        gauge_source="GRDC station 1234150, approximate",
    ),
    Station(
        "Akokoro G5196 (Teso)",
        "Uganda dev",
        "UGA",
        "gauge",
        {"": OCT_DEC},
        gauge=(1.80, 33.90),
        gauge_source="spoke constants, GloFAS reporting point G5196",
    ),
]
for _id, _nm, _rec in NGA_GRDC:
    STATIONS.append(
        Station(
            f"{_nm} (GRDC {_id})",
            "Nigeria, benchmark gauge test",
            "NGA",
            "gauge",
            {"": (7, 8, 9, 10, 11)},
            grdc_id=_id,
            gauge_source="GRDC file",
            recorded=_rec,
        )
    )

_names = [s.name for s in STATIONS]
if len(_names) != len(set(_names)):
    raise ValueError("station names repeat")
