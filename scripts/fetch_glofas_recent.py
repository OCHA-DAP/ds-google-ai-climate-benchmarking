"""Extend each incumbent GloFAS series to the present from the Copernicus Early Warning Data Store.

The spokes' GloFAS reanalysis copies stop where their last download stopped (Somalia v5 and
Nepal v4 at 2023, Bangladesh v4 at 2022, Chad v4 at 2024), so the year ledger's incumbent
column is blank after that. This script fetches the consolidated reanalysis
(`cems-glofas-historical`) for the missing years at each incumbent's GloFAS cell, the same
version the framework runs on, and writes one tidy parquet that `incumbents.py` appends to the
spoke series:

    outputs/glofas_recent.parquet   columns: framework, station, version, date, q

and copies it to the project blob (`incumbents.RECENT_BLOB`), which is where `incumbents.py`
reads it from, so the hours of queueing are not held on one laptop.

Cells are the ones the spokes use: Somali stations from `ds-aa-som-floods` constants (v5),
Chatara from the Nepal spoke's GloFAS station list, N'Djamena from the Chad spoke constants,
Bahadurabad from the Bangladesh spoke config (v4). Each request is a small box around the cell
(0.3 degrees), one per station and year; the nearest grid cell is taken.

Needs a Copernicus key in ~/.cdsapirc (the EWDS endpoint accepts the CDS key). Requests queue
on the EWDS side for hours, so all requests are submitted first and then polled together; the
request ids are kept in outputs/glofas_recent/jobs.json and a rerun resumes from them. Raw boxes
are kept under outputs/glofas_recent/ so a rerun only fetches what is missing.

Nothing is written or uploaded unless every request asked for was fetched. A selection the
store refuses (HTTP 400: a year or version it does not serve) and a request that fails in its
queue are recorded in jobs.json and named when the run stops; a rerun submits them again, and
--years leaves out a year the store does not serve. Any other error (the key, the network, the
store itself) raises where it happens, and a rerun resumes. The new rows are merged into the
copy on the blob, not into a local file that may hold less, and the merged table must hold one
value a day at every station, apart from the days the store did not serve
(`incumbents.STORE_GAPS`).

Usage:
    uv run scripts/fetch_glofas_recent.py                 # all missing years to the current year
    uv run scripts/fetch_glofas_recent.py --years 2024 2025 --frameworks Somalia
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import sys
import time
from pathlib import Path

import cdsapi
import ocha_stratus as stratus
import pandas as pd
import requests
import xarray as xr

EWDS_URL = "https://ewds.climate.copernicus.eu/api"
RAW = Path("outputs/glofas_recent")
OUT = Path("outputs/glofas_recent.parquet")

# framework -> (version, first missing year, {station: (lat, lon)})
POINTS = {
    "Somalia": (
        "version_5_0",
        2024,
        {
            "belet_weyne": (4.725, 45.225),
            "bulo_burti": (3.825, 45.575),
            "jowhar": (2.775, 45.525),
            "luuq": (3.725, 42.525),
            "bardheere": (2.325, 42.225),
            "bualle": (1.225, 42.575),
            "dollow": (4.175, 42.075),
        },
    ),
    # the cell whose 2023 values equal the spoke's Chatara series to the decimal (the gauge itself
    # sits at about 26.95, 87.15; the GloFAS cell for it is one row south)
    "Nepal 2025 (Chatara)": ("version_4_0", 2024, {"Chatara": (26.825, 87.125)}),
    "Chad 2025": ("version_4_0", 2025, {"ndjamena": (12.125, 15.025)}),
    # the cell whose 2022 peak equals the spoke's Bahadurabad series; starts at 2022 because the
    # spoke copy keeps the end-of-window stamp, so its last day (31 Dec 2022) is followed by the
    # 1 Jan 2023 stamp that the store serves inside the 2022 request
    "Bangladesh 2025 (Bahadurabad)": ("version_4_0", 2022, {"Bahadurabad": (25.175, 89.675)}),
}
BOX = 0.15  # half-width of the request box in degrees

# EWDS stamps each daily mean at the end of its 24-hour window (a year runs 2 Jan to 1 Jan). The
# spokes' copies differ: Chad, Nepal and Somalia stamp it at the start of the day (1 Jan to
# 31 Dec), Bangladesh keeps the end-of-window stamp. Days shifted to each spoke's convention so
# the series join without a gap or a double day; established on overlap years the spokes already
# hold (outputs/glofas_recent/verify/, docs/rescore-2026-11.md), where the fetched cell equals the
# spoke copy to the decimal once shifted.
STAMP_SHIFT_DAYS = {
    "Somalia": -1,
    "Nepal 2025 (Chatara)": -1,
    "Chad 2025": -1,
    "Bangladesh 2025 (Bahadurabad)": 0,
}


JOBS = RAW / "jobs.json"
REFUSED = 400  # the store's answer to a selection it does not serve ("invalid request")
RETRY = ("rejected", "failed", "dismissed")  # outcomes recorded in JOBS that a rerun submits again
MAX_WAIT_HOURS = 24.0


def _client() -> cdsapi.Client:
    rc = Path.home() / ".cdsapirc"
    if not rc.exists():
        raise FileNotFoundError("~/.cdsapirc missing: a Copernicus key is needed for EWDS")
    lines = dict(line.strip().split(": ", 1) for line in rc.read_text().splitlines() if ":" in line)
    return cdsapi.Client(url=EWDS_URL, key=lines["key"], wait_until_complete=False, quiet=True)


def query_for(version: str, year: int, lat: float, lon: float) -> dict:
    return {
        "system_version": version,
        "hydrological_model": "lisflood",
        "product_type": "consolidated",
        "variable": "average_river_discharge_in_the_last_24_hours",
        "timespan": "time_mean",
        "year": str(year),
        "month": [f"{m:02d}" for m in range(1, 13)],
        "day": [f"{d:02d}" for d in range(1, 32)],
        "data_format": "netcdf",
        "download_format": "unarchived",
        "area": [lat + BOX, lon - BOX, lat - BOX, lon + BOX],
    }


def submit_all(client, wanted: list[tuple[str, str, str, int, float, float, Path]]) -> dict:
    """Submit every missing request; returns {target name: request id}, persisted to JOBS.

    Only the store's refusal of the selection itself (HTTP 400) is recorded, as `rejected: ...`,
    so that the other requests still go out; `main` then stops and names it. Every other error
    raises: a key or a licence that is not in order (401, 403), a dataset the store does not
    know (404), a store or a network that cannot answer. A network error is not a refusal, and
    recording it as one would drop the year for good. What was submitted before the error is
    already in JOBS, and a rerun submits a recorded refusal or failure again."""
    RAW.mkdir(parents=True, exist_ok=True)
    jobs = json.loads(JOBS.read_text()) if JOBS.exists() else {}
    for fw, st, version, year, lat, lon, target in wanted:
        if target.exists():
            continue
        if target.name in jobs and not jobs[target.name].startswith(RETRY):
            continue
        try:
            res = client.retrieve("cems-glofas-historical", query_for(version, year, lat, lon))
        except requests.HTTPError as e:
            if e.response is None or e.response.status_code != REFUSED:
                raise
            reason = " ".join(str(e).split())[:300]
            print(
                f"{fw} {st} {version} {year}: REFUSED by the store: {reason}",
                file=sys.stderr,
                flush=True,
            )
            jobs[target.name] = f"rejected: {reason}"
        else:
            jobs[target.name] = res.request_id
            print(f"submitted {fw} {st} {version} {year}: {res.request_id}", flush=True)
        JOBS.write_text(json.dumps(jobs, indent=1))
    return jobs


def _headers() -> dict:
    rc = Path.home() / ".cdsapirc"
    lines = dict(line.strip().split(": ", 1) for line in rc.read_text().splitlines() if ":" in line)
    return {"PRIVATE-TOKEN": lines["key"]}


def poll_and_download(
    jobs: dict, poll_s: int = 300, max_wait_s: float = MAX_WAIT_HOURS * 3600
) -> dict:
    """Poll the submitted requests on the EWDS jobs API until each is downloaded or has failed,
    for at most `max_wait_s`. A request that failed is recorded in JOBS, so a rerun submits it
    again. Requests still queued at the limit raise TimeoutError; their ids stay in JOBS, so a
    rerun waits on the same requests."""
    outcome = {}
    pending = {}
    for n, rid in jobs.items():
        if rid.startswith(RETRY):
            outcome[n] = rid
        elif (RAW / n).exists():
            outcome[n] = "downloaded"
        else:
            pending[n] = rid

    def failed(n: str, why: str) -> None:
        outcome[n] = jobs[n] = why
        JOBS.write_text(json.dumps(jobs, indent=1))
        print(f"{n}: {why}", file=sys.stderr, flush=True)
        del pending[n]

    deadline = time.monotonic() + max_wait_s
    while pending:
        for n, rid in list(pending.items()):
            r = requests.get(f"{EWDS_URL}/retrieve/v1/jobs/{rid}", headers=_headers(), timeout=60)
            if r.status_code in (401, 403):
                raise PermissionError(
                    f"EWDS answered {r.status_code} to the status query for {n}: the key in "
                    "~/.cdsapirc is not accepted"
                )
            if r.status_code == 404:
                failed(n, f"failed: the store no longer knows request {rid}")
                continue
            if r.status_code != 200:
                print(
                    f"{n}: status query {r.status_code}, asking again", file=sys.stderr, flush=True
                )
                continue
            status = r.json().get("status")
            if status == "successful":
                res = requests.get(
                    f"{EWDS_URL}/retrieve/v1/jobs/{rid}/results", headers=_headers(), timeout=60
                )
                res.raise_for_status()
                href = res.json()["asset"]["value"]["href"]
                # written beside the target and renamed when whole: a download cut short leaves
                # no file a rerun would take for the year
                part = RAW / f"{n}.part"
                with requests.get(href, stream=True, timeout=600) as dl:
                    dl.raise_for_status()
                    with open(part, "wb") as f:
                        f.writelines(dl.iter_content(1 << 20))
                part.replace(RAW / n)
                outcome[n] = "downloaded"
                print(f"downloaded {n}", flush=True)
                del pending[n]
            elif status in ("failed", "dismissed", "rejected"):
                failed(n, f"{status}: {str(r.json().get('metadata', {}))[:200]}")
        if pending:
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"{len(pending)} request(s) still queued after {max_wait_s / 3600:g} hours: "
                    f"{sorted(pending)}. Their ids are in {JOBS}; a rerun waits on the same requests."
                )
            print(f"{len(pending)} pending at {dt.datetime.now(dt.UTC):%H:%MZ}", flush=True)
            time.sleep(min(poll_s, max(0.0, deadline - time.monotonic())))
    return outcome


def cell_series(path: Path, lat: float, lon: float, shift_days: int) -> pd.Series:
    ds = xr.open_dataset(path)
    var = "dis24" if "dis24" in ds else next(iter(ds.data_vars))
    da = ds[var]
    tdim = "valid_time" if "valid_time" in da.dims else "time"
    s = da.sel(latitude=lat, longitude=lon, method="nearest").to_series()
    s.index = pd.to_datetime(s.index.get_level_values(tdim) if s.index.nlevels > 1 else s.index)
    s = s.dropna()
    if s.empty:
        raise ValueError(f"{path}: no values at the nearest cell to ({lat}, {lon})")
    if s.index.min().dayofyear != 2:
        raise ValueError(
            f"{path}: expected an end-of-window stamp starting 2 January, got {s.index.min().date()}"
        )
    s.index = s.index + pd.Timedelta(days=shift_days)  # see STAMP_SHIFT_DAYS
    return s.rename("q")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--years",
        type=int,
        nargs="*",
        help="years to fetch (default: each framework's missing years to now)",
    )
    p.add_argument("--frameworks", nargs="*", default=list(POINTS))
    p.add_argument(
        "--max-wait-hours",
        type=float,
        default=MAX_WAIT_HOURS,
        help="stop waiting on the store's queue after this long (a rerun resumes)",
    )
    a = p.parse_args(argv)
    client = _client()
    this_year = dt.date.today().year
    wanted = []
    for fw in a.frameworks:
        version, first, stations = POINTS[fw]
        years = a.years or list(range(first, this_year + 1))
        for st, (lat, lon) in stations.items():
            for y in years:
                wanted.append(
                    (
                        fw,
                        st,
                        version,
                        y,
                        lat,
                        lon,
                        RAW / f"{fw.split()[0].lower()}_{st}_{version}_{y}.nc",
                    )
                )
    jobs = submit_all(client, wanted)
    outcome = poll_and_download(jobs, max_wait_s=a.max_wait_hours * 3600)
    missing = [
        (fw, st, version, y, outcome.get(target.name, "never submitted"))
        for fw, st, version, y, _, _, target in wanted
        if not target.exists()
    ]
    if missing:
        for fw, st, version, y, why in missing:
            print(f"{fw} {st} {version} {y}: not fetched ({why})", file=sys.stderr)
        raise SystemExit(
            f"{len(missing)} of {len(wanted)} requests were not fetched, so nothing was written or "
            "uploaded: a file short of a year would end or break a series without a trace. A rerun "
            "submits them again; if the store does not serve a year, name the years it does with "
            "--years."
        )
    frames = []
    for fw, st, version, y, lat, lon, target in wanted:
        s = cell_series(target, lat, lon, STAMP_SHIFT_DAYS[fw])
        print(
            f"{fw} {st} {version} {y}: {s.index.min().date()} to {s.index.max().date()}, {len(s)} days"
        )
        frames.append(
            pd.DataFrame(
                {"framework": fw, "station": st, "version": version, "date": s.index, "q": s.values}
            )
        )
    if not frames:
        raise SystemExit("nothing fetched")
    new = pd.concat(frames, ignore_index=True)
    from incumbents import RECENT_BLOB, daily_problem

    import cache

    # Merged into the copy on the blob, the one incumbents.py reads: a local file left by an
    # earlier or a narrower run can hold fewer stations and years, and would replace it.
    key = ["framework", "station", "date"]
    blob = stratus.get_container_client("projects", "dev").get_blob_client(RECENT_BLOB)
    if blob.exists():
        old = pd.read_parquet(io.BytesIO(blob.download_blob().readall()))
        old = old.merge(new[key].drop_duplicates(), on=key, how="left", indicator=True)
        old = old[old["_merge"] == "left_only"].drop(columns="_merge")
        new = pd.concat([old, new], ignore_index=True)
    new = new.sort_values(key).reset_index(drop=True)
    for (fw, st), g in new.groupby(["framework", "station"]):
        problem = daily_problem(pd.DatetimeIndex(g["date"]), fw)
        if problem:
            raise ValueError(
                f"{fw} {st}: the merged series does not hold one value a day ({problem}); "
                "nothing written or uploaded"
            )
    new.to_parquet(OUT, index=False)
    cache.blob_upload(OUT, RECENT_BLOB, overwrite=True)
    print(f"wrote {OUT}: {len(new)} rows; copied to the blob as {RECENT_BLOB}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
