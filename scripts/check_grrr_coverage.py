"""Where does Google's November 2026 release have usable output?

Three checks, because "coverage" has more than one failure mode:

1. **Is there a basin at all?** Every outlet in the release's outlet file is joined to a
   country (Natural Earth 50m admin-0) and the basins with and without predictions are counted
   per country.
2. **Is the series real?** A basin can exist and be all NaN. For each country, `--sample`
   basins are drawn at random; each one's 128-basin chunk is read in full from both stores,
   and the NaN share and the number of all-NaN basins in that chunk are reported.
3. **What do the stores hold?** Dates, issue days, leads and return periods of this release and
   of the 2023 bucket, read from the stores, and the lead-0 identity
   (Reanalysis[T] == Reforecast[T+1d, lead 0]) checked on every issue day at one basin.

The countries are the anticipatory action portfolio in reference/portfolio.toml unless
`--iso` names others.

Writes:
    outputs/distributed_model_2026_11_basins_by_country.csv   every basin: id, lat, lon, iso,
                                                              has_prediction (78 MB; the impact
                                                              evaluation's point stage reads it)
    results/coverage/countries.csv            per portfolio country: basins, with and without predictions
    results/coverage/missing_by_country.csv   where the basins without predictions are
    results/coverage/totals.json              release-wide counts
    results/coverage/nan_sample.csv           per sampled chunk: NaN shares, all-NaN counts
    results/coverage/releases.json            what each store holds, and the identity check

Usage:
    uv run scripts/check_grrr_coverage.py
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tomllib
import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).parent))
import provenance
from grrr_2026_11 import RELEASE, open_release, verify_identity
from grrr_releases import ANON, BASES
from paths import CACHE, OUTPUTS, REFERENCE

import cache

IDENTITY_BASIN = "subhybas_1121902040"  # a large river in Nigeria

# Natural Earth admin-0 at 1:50m, pinned to the commit the benchmark was built on and checked
# by hash, so the outlet-to-country join cannot change under it.
NE_COMMIT = "9380cca83db5f9aef52d5e762765100745f84b27"
NE_URL = (
    f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{NE_COMMIT}/geojson/"
    "ne_50m_admin_0_countries.geojson"
)
NE_SHA256 = "3e458fc036ad0a66411f2c1e6cac49c5d7bfb81cb1123bc513b22511a2b7fdeb"
# Polygons Natural Earth gives no ISO code (ISO_A3 and ISO_A3_EH both -99). An outlet inside
# one is counted under the country whose impact record covers that territory, where one of the
# scored countries does; the others keep Natural Earth's own code, which is not an ISO code
# and joins no record. This is a rule for pairing rivers with the impact record that covers
# them, and says nothing about status (the site's footer carries the disclaimer).
NE_NO_ISO = {
    # Somaliland: EM-DAT files its floods under Somalia (2004-0499-SOM, 2010-0115-SOM)
    "SOL": ("SOM", "Somalia"),
    # Kosovo: EM-DAT files its floods under Serbia (2013-0379-SRB, 2016-0446-SRB)
    "KOS": ("SRB", "Serbia"),
    "CYN": None,  # Northern Cyprus: Cyprus is not a scored country; stays CYN
    "KAS": None,  # Siachen Glacier: disputed between two scored countries; stays KAS
}
CHUNK = 128  # basins per zarr chunk along gauge_id, in both stores


def natural_earth(cache: Path) -> gpd.GeoDataFrame:
    f = cache / "ne_50m_admin_0_countries.geojson"
    if not f.exists():
        cache.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(NE_URL, f)
    got = hashlib.sha256(f.read_bytes()).hexdigest()
    if got != NE_SHA256:
        raise ValueError(
            f"{f} is not the pinned Natural Earth file (sha256 {got[:12]}, expected "
            f"{NE_SHA256[:12]}); delete it to download the pinned one"
        )
    ne = gpd.read_file(f)[["ADM0_A3", "ISO_A3", "ISO_A3_EH", "NAME", "geometry"]]
    # ISO_A3 is -99 for France and Norway, which ISO_A3_EH fills, and for the polygons that
    # have no ISO code at all, which NE_NO_ISO lists one by one
    iso = ne.ISO_A3.where(ne.ISO_A3 != "-99", ne.ISO_A3_EH)
    none = iso == "-99"
    unknown = sorted(set(ne.ADM0_A3[none]) - set(NE_NO_ISO))
    if unknown:
        raise ValueError(
            f"Natural Earth polygons with no ISO code that NE_NO_ISO does not list: {unknown}"
        )
    for adm0, to in NE_NO_ISO.items():
        rows = ne["ADM0_A3"] == adm0
        if not rows.any():
            raise ValueError(f"NE_NO_ISO lists {adm0}, which is not in the Natural Earth file")
        iso[rows] = to[0] if to else adm0
        if to:
            ne.loc[rows, "NAME"] = to[1]
    ne["iso"] = iso
    return ne


def basins_by_country(cache: Path) -> pd.DataFrame:
    _, _, return_periods, outlets = open_release()
    o = outlets.to_dataframe().reset_index()
    o["has_prediction"] = o.gauge_id.isin(return_periods.index)
    missing_outlet = (~return_periods.index.isin(o.gauge_id)).sum()
    if missing_outlet:
        print(
            f"note: {missing_outlet} basins with predictions have no outlet location",
            file=sys.stderr,
        )
    g = gpd.GeoDataFrame(o, geometry=gpd.points_from_xy(o.longitude, o.latitude), crs="EPSG:4326")
    j = gpd.sjoin(g, natural_earth(cache), how="left", predicate="within")
    # an outlet on the coast or in a lake can fall outside every polygon: keep it, iso = NaN
    return j[["gauge_id", "latitude", "longitude", "iso", "NAME", "has_prediction"]].rename(
        columns={"NAME": "country"}
    )


def sample_nan(by_country: pd.DataFrame, isos: list[str], n: int, seed: int) -> pd.DataFrame:
    reanalysis, reforecast, _, _ = open_release()
    ids = pd.Index(reanalysis.gauge_id.values)
    times = pd.to_datetime(reanalysis.time.values)
    area = cache.hybas_attributes().UP_AREA
    area.index = "subhybas_" + area.index.astype(str)
    with_pred = by_country[by_country.has_prediction]
    rng = np.random.default_rng(seed)
    rows = []
    for iso in isos:
        pool = with_pred[with_pred.iso == iso]
        if pool.empty:
            raise LookupError(f"{iso}: no basin with predictions joined to this country")
        for gid in pool.sample(min(n, len(pool)), random_state=int(rng.integers(1 << 31))).gauge_id:
            i = ids.get_loc(gid)
            c0 = (i // CHUNK) * CHUNK
            sl = slice(c0, min(c0 + CHUNK, len(ids)))
            ra = reanalysis.streamflow.isel(gauge_id=sl).values
            rf = reforecast.streamflow.isel(gauge_id=sl).values
            gap = np.isnan(ra)
            holed = np.flatnonzero(gap.any(axis=1))  # basins of the chunk with at least one NaN day
            gap_days = times[gap.any(axis=0)]
            holed_area = area.reindex(ids[sl][holed]).dropna()
            rows.append(
                {
                    "iso": iso,
                    "gauge_id": gid,
                    "chunk_start": c0,
                    "chunk_basins": ra.shape[0],
                    "reanalysis_nan_pct": 100 * float(gap.mean()),
                    "reforecast_nan_pct": 100 * float(np.isnan(rf).mean()),
                    "reanalysis_allnan_basins": int(gap.all(axis=1).sum()),
                    "reforecast_allnan_basins": int(np.isnan(rf).all(axis=(1, 2)).sum()),
                    "reanalysis_nan_basins": len(holed),
                    "reanalysis_nan_first_day": str(gap_days.min().date()) if len(gap_days) else "",
                    "reanalysis_nan_last_day": str(gap_days.max().date()) if len(gap_days) else "",
                    "reanalysis_nan_largest_basin_km2": float(holed_area.max())
                    if len(holed_area)
                    else np.nan,
                    "this_basin_has_nan": bool(gap[i - c0].any()),
                    "this_basin_reanalysis_max": float(np.nanmax(ra[i - c0])),
                }
            )
            print(rows[-1], flush=True)
    return pd.DataFrame(rows)


def store_facts() -> dict:
    """Dates, issue days, leads and return periods of both releases, read from the stores, and
    the lead-0 identity checked at one basin of the 2026 release."""
    out = {}
    for rel, base in BASES.items():
        ra = xr.open_zarr(base + "reanalysis/streamflow.zarr/", chunks=None, storage_options=ANON)
        rf = xr.open_zarr(base + "reforecast/streamflow.zarr/", chunks=None, storage_options=ANON)
        leads = rf.lead_time.values.astype("timedelta64[D]").astype(int)
        out[rel] = {
            "path": base,
            "basins": int(ra.sizes["gauge_id"]),
            "reanalysis_start": str(ra.time.values[0])[:10],
            "reanalysis_end": str(ra.time.values[-1])[:10],
            "reanalysis_days": int(ra.sizes["time"]),
            "reforecast_first_issue": str(rf.issue_time.values[0])[:10],
            "reforecast_last_issue": str(rf.issue_time.values[-1])[:10],
            "reforecast_issues": int(rf.sizes["issue_time"]),
            "lead_min_days": int(leads.min()),
            "lead_max_days": int(leads.max()),
        }
    reanalysis, reforecast, return_periods, _ = open_release()
    out["2026"]["return_periods_years"] = [float(c) for c in return_periods.columns]
    out["2026"]["return_period_gaps"] = int(return_periods.isna().sum().sum())
    n = verify_identity(
        reanalysis.streamflow.sel(gauge_id=IDENTITY_BASIN).compute(),
        reforecast.streamflow.sel(gauge_id=IDENTITY_BASIN).compute(),
    )
    out["identity"] = {"basin": IDENTITY_BASIN, "issue_days_checked": n, "issue_days_equal": n}
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--iso", nargs="+", help="ISO3 codes to report and sample (default: the portfolio)"
    )
    p.add_argument("--sample", type=int, default=3, help="basins (chunks) to read per country")
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args(argv)
    portfolio = tomllib.loads((REFERENCE / "portfolio.toml").read_text())
    isos = a.iso or portfolio["countries"]
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    inputs = {
        "release": RELEASE,
        "countries": "Natural Earth 50m admin-0",
        "portfolio": "reference/portfolio.toml",
    }

    bc = basins_by_country(CACHE)
    bc.to_csv(OUTPUTS / f"{RELEASE}_basins_by_country.csv", index=False)
    print(f"outlets {len(bc)}, with predictions {int(bc.has_prediction.sum())}")

    summary = (
        bc[bc.iso.isin(isos)]
        .groupby(["iso", "country"])
        .has_prediction.agg(basins="size", with_prediction="sum")
        .assign(missing=lambda t: t.basins - t.with_prediction)
        .reset_index()
        .sort_values("iso")
    )
    unmatched = [i for i in isos if i not in set(summary.iso)]
    if unmatched:
        raise LookupError(
            f"no basin outlet joined to {unmatched}; check the ISO3 code against Natural Earth"
        )
    summary["flood"] = summary.iso.isin(portfolio["flood"])
    provenance.write_table(summary, "coverage/countries.csv", script=__file__, inputs=inputs)
    print(summary.to_string(index=False))
    miss = bc[~bc.has_prediction]
    by = (
        miss.groupby(["iso", "country"], dropna=False)
        .size()
        .rename("basins_without_prediction")
        .reset_index()
        .sort_values("basins_without_prediction", ascending=False)
    )
    provenance.write_table(by, "coverage/missing_by_country.csv", script=__file__, inputs=inputs)
    nojoin = bc[bc.iso.isna()]
    totals = {
        "outlets": len(bc),
        "with_prediction": int(bc.has_prediction.sum()),
        "missing": int((~bc.has_prediction).sum()),
        "missing_lat_min": float(miss.latitude.min()),
        "outside_every_country": len(nojoin),
        "outside_every_country_with_prediction": int(nojoin.has_prediction.sum()),
        "portfolio_countries": len(summary),
        "portfolio_countries_complete": int((summary.missing == 0).sum()),
    }
    provenance.write_json(totals, "coverage/totals.json", script=__file__, inputs=inputs)

    s = sample_nan(bc, isos, a.sample, a.seed)
    provenance.write_table(
        s,
        "coverage/nan_sample.csv",
        script=__file__,
        inputs={**inputs, "sample": a.sample, "seed": a.seed},
    )
    print(
        f"sampled {len(s)} chunks ({int(s.chunk_basins.sum())} basins): "
        f"max NaN share reanalysis {s.reanalysis_nan_pct.max():.3f}%, reforecast {s.reforecast_nan_pct.max():.3f}%; "
        f"all-NaN basins {int(s.reanalysis_allnan_basins.sum())} / {int(s.reforecast_allnan_basins.sum())}"
    )
    provenance.write_json(
        store_facts(), "coverage/releases.json", script=__file__, inputs={"releases": BASES}
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
