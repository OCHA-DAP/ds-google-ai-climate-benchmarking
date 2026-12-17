"""One loader for both public GRRR releases, so a re-score can run the same code on each.

- 2023: `model_id_8583a5c2_v0`, gauge-keyed `hybas_<id>`, reanalysis 1980-01-01 to 2023-12-23,
  return periods in `return_periods.zarr`.
- 2026: `distributed_model_2026_11`, basin-keyed `subhybas_<id>`, reanalysis 1980-12-31 to
  2025-12-30, return periods in `return_periods.parquet`.

The HydroBASINS number is the same in both, so one `hybas_<id>` addresses both releases.
Every function raises if the id is absent or the series has missing values.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import xarray as xr

ANON = {"token": "anon"}
BASES = {
    "2023": "gs://flood-forecasting/hydrologic_predictions/model_id_8583a5c2_v0/",
    "2026": "gs://flood-forecasting/hydrologic_predictions/distributed_model_2026_11/",
}
_stores: dict[tuple[str, str], xr.Dataset] = {}


def _open(release: str, name: str) -> xr.Dataset:
    key = (release, name)
    if key not in _stores:
        _stores[key] = xr.open_zarr(BASES[release] + name, chunks=None, storage_options=ANON)
    return _stores[key]


def gauge_key(release: str, hybas_id: str) -> str:
    if not hybas_id.startswith("hybas_"):
        raise ValueError(f"expected a hybas_ id, got {hybas_id}")
    return hybas_id if release == "2023" else "sub" + hybas_id


def reanalysis(release: str, hybas_id: str) -> pd.Series:
    """Daily reanalysis discharge as a Series indexed by day (left-labelled)."""
    ds = _open(release, "reanalysis/streamflow.zarr/")
    gid = gauge_key(release, hybas_id)
    if gid not in ds.gauge_id.values:
        raise KeyError(f"{gid} not in the {release} reanalysis")
    s = ds.streamflow.sel(gauge_id=gid).compute().to_series()
    s.index = pd.to_datetime(s.index).normalize()
    s.index.name = "date"
    if s.isna().any():
        raise ValueError(f"{gid}: {int(s.isna().sum())} NaN days in the {release} reanalysis")
    return s.rename("q")


def shipped_return_periods(release: str, hybas_id: str) -> dict[float, float]:
    """The return-period discharges each release ships, keyed by years."""
    gid = gauge_key(release, hybas_id)
    if release == "2026":
        rp = pd.read_parquet(BASES[release] + "return_periods.parquet", storage_options=ANON)
        if gid not in rp.index:
            raise KeyError(f"{gid} not in the 2026 return-period table")
        return {float(c): float(rp.loc[gid, c]) for c in rp.columns}
    ds = _open(release, "return_periods.zarr/")
    if gid not in ds.gauge_id.values:
        raise KeyError(f"{gid} not in the 2023 return_periods.zarr")
    sub = ds.sel(gauge_id=gid).compute()
    out = {}
    for name in sub.data_vars:
        val = float(np.asarray(sub[name].values).ravel()[0])
        yrs = "".join(ch for ch in str(name) if ch.isdigit() or ch == ".")
        if yrs:
            out[float(yrs)] = val
    if not out:
        raise ValueError(
            f"could not read return periods for {gid}: variables {list(sub.data_vars)}"
        )
    return out


# Two levels closer than this, relatively, are the same value: far above the rounding of a
# logarithm and its inverse (about 1e-16), far below the spacing of any two values scored
# (single-precision flows differ by 6e-8 or more, counts of people or dollars by more).
SAME_VALUE = 1e-12


def at_value(level: float, values) -> float:
    """`level`, or the one of `values` it equals to within rounding.

    A level found by interpolating between the values of a record comes out a rounding above
    or below a value it falls on, so the day or year holding that value reached the level or
    missed it by accident. Taken as the value itself, it reaches it. Used by both estimators
    here, the Weibull plotting position and the empirical quantile."""
    v = np.asarray(values, dtype=float)
    near = v[np.isclose(v, level, rtol=SAME_VALUE, atol=0.0)]
    return float(near[np.argmin(np.abs(near - level))]) if near.size else float(level)


def weibull_threshold(annual_max: np.ndarray, target_rp: float, as_written: bool = False) -> float:
    """Discharge at `target_rp` by Weibull plotting position, log-log interpolation.

    Same estimator as ds-aa-som-floods `src/utils.weibull_threshold`. NaN when the target
    exceeds the record length (no extrapolation).

    Where the level is one of the values themselves it is returned as that value. That is the
    case when the target falls on a plotting position ((n + 1) / k for a whole k), or between
    two tied values. The interpolation goes through a logarithm and back, which does not
    return a number exactly, so without this the year that defines the level reached it or
    missed it by rounding, and with it every tied year.

    `as_written=True` gives the interpolated level with no such correction, which is what
    ds-aa-som-floods computes. It is for reproducing that repository's published numbers and
    nothing else (decision 0009).
    """
    am = np.sort(np.asarray(annual_max, dtype=float))[::-1]
    n = len(am)
    rps = (n + 1) / np.arange(1, n + 1)
    if target_rp > rps[0]:
        return float("nan")
    vals = np.maximum(am[::-1], 1e-3)
    thr = float(np.exp(np.interp(np.log(target_rp), np.log(rps[::-1]), np.log(vals))))
    if as_written:
        return thr
    return at_value(thr, vals)


def empirical_quantile_threshold(annual_max: pd.Series, rp: float) -> float:
    """ds-aa-npl-flooding notebook 02.0 convention: quantile 1 - 1/rp of the annual maxima.
    Where that is one of the maxima it is returned as that value (`at_value`)."""
    return at_value(float(annual_max.quantile(1 - 1 / rp)), annual_max.dropna().values)
