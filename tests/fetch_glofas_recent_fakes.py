"""Checks of fetch_glofas_recent.py and incumbents._extend with the store, the blob and the
clock replaced by stand-ins. Nothing here talks to the Copernicus store or writes to the blob.

Each check is one way a fetch can go wrong and what the script must do about it:

- a network error while submitting is not recorded as a refusal, and a rerun submits the year;
- the store's refusal (HTTP 400) is recorded, the other requests still go out, and a rerun
  submits the refused year again;
- a key or licence error (403) raises and records nothing;
- an entry an earlier run recorded as rejected is submitted again;
- polling stops after the time limit instead of looping;
- a request id the store no longer knows is a failure a rerun resubmits;
- a download cut short leaves no file under the year's name;
- a year that was not fetched stops the run before anything is written or uploaded;
- a run for fewer stations or years keeps what the blob copy already holds;
- a hole in the merged table stops the upload;
- the loader refuses fetched years with a hole, and accepts the day the store did not serve.

    uv run tests/fetch_glofas_recent_fakes.py            # the script in scripts/
    uv run tests/fetch_glofas_recent_fakes.py <path>     # another copy of it, e.g. an old one
"""

import importlib.util
import inspect
import io
import json
import sys
import tempfile
import traceback
import types
import uuid
from pathlib import Path

import pandas as pd
import requests

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import incumbents

import cache

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "scripts" / "fetch_glofas_recent.py"


def fresh(tmp: Path):
    spec = importlib.util.spec_from_file_location(f"fgr_{uuid.uuid4().hex}", SRC)
    F = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(F)
    F.RAW = tmp / "glofas_recent"
    F.JOBS = F.RAW / "jobs.json"
    F.OUT = tmp / "glofas_recent.parquet"
    return F


def http_error(code: int) -> requests.HTTPError:
    r = requests.Response()
    r.status_code, r.reason, r.url = code, "x", "https://ewds.example/execution"
    return requests.HTTPError(f"{code} Client Error: invalid request", response=r)


class Client:
    """Answers `retrieve` from a list, in order: an exception is raised, a string is a request id."""

    def __init__(self, plan):
        self.plan, self.years = list(plan), []

    def retrieve(self, name, query):
        self.years.append(int(query["year"]))
        step = self.plan.pop(0)
        if isinstance(step, Exception):
            raise step
        return types.SimpleNamespace(request_id=step)


def wanted(F, years, fw="Chad 2025", st="ndjamena"):
    version = F.POINTS[fw][0]
    lat, lon = F.POINTS[fw][2][st]
    return [
        (fw, st, version, y, lat, lon, F.RAW / f"{fw.split()[0].lower()}_{st}_{version}_{y}.nc")
        for y in years
    ]


class Resp:
    def __init__(self, code, body=None):
        self.status_code, self._body = code, body or {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise http_error(self.status_code)


class Download:
    def __init__(self, cut=False):
        self.cut = cut

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, n):
        yield b"first megabyte"
        if self.cut:
            raise requests.ConnectionError("connection dropped mid-download")
        yield b"rest"


def http(status_of, cut=False):
    """A stand-in for the `requests` module: `status_of(request id)` gives the status reply."""

    def get(url, **kw):
        if url.endswith("/results"):
            return Resp(200, {"asset": {"value": {"href": "https://download.example/file"}}})
        if "/retrieve/v1/jobs/" in url:
            return status_of(url.rsplit("/", 1)[1])
        return Download(cut)

    return types.SimpleNamespace(
        get=get, HTTPError=requests.HTTPError, ConnectionError=requests.ConnectionError
    )


class Clock:
    """Stands in for `time`: sleeping moves the clock and is counted; too many sleeps is a loop."""

    def __init__(self, limit=60):
        self.t, self.sleeps, self.limit = 0.0, 0, limit

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.sleeps += 1
        self.t += s
        if self.sleeps > self.limit:
            raise RuntimeError(f"still polling after {self.sleeps} sleeps: the loop has no bound")


def poll(F, jobs, **kw):
    if "max_wait_s" in inspect.signature(F.poll_and_download).parameters:
        return F.poll_and_download(jobs, **kw)
    kw.pop("max_wait_s", None)
    return F.poll_and_download(jobs, **kw)


def series_for(path, lat, lon, shift):
    y = int(Path(path).stem.rsplit("_", 1)[1])
    d = pd.date_range(f"{y}-01-01", f"{y}-12-31", freq="D")
    return pd.Series(float(y), index=d, name="q")


class Blob:
    def __init__(self, table):
        self.table = table

    def get_container_client(self, *a, **k):
        return self

    def get_blob_client(self, name):
        return self

    def exists(self):
        return self.table is not None

    def download_blob(self):
        buf = io.BytesIO()
        self.table.to_parquet(buf, index=False)
        return types.SimpleNamespace(readall=buf.getvalue)


def run_main(F, argv, plan, blob_table, status_of=lambda rid: Resp(200, {"status": "successful"})):
    """main() with the client, the store, the blob and the netCDF reader replaced. Returns the
    table that was uploaded, or None when nothing was."""
    F._client = lambda: Client(plan)
    F._headers = dict
    F.requests = http(status_of)
    F.time = Clock()
    F.cell_series = series_for
    if hasattr(F, "stratus"):
        F.stratus = Blob(blob_table)
    uploaded = []
    real = cache.blob_upload
    cache.blob_upload = lambda local, name, **k: uploaded.append(pd.read_parquet(local))
    try:
        F.main(argv)
    finally:
        cache.blob_upload = real
    return uploaded[0] if uploaded else None


# ------------------------------------------------------------------------------------ checks
def t_network_error_is_not_a_refusal(F):
    w = wanted(F, [2024, 2025, 2026])
    c = Client(["id-2024", requests.ConnectionError("timed out"), "id-2026"])
    try:
        F.submit_all(c, w)
    except requests.ConnectionError:
        pass
    else:
        raise AssertionError("the network error did not raise: " + F.JOBS.read_text())
    jobs = json.loads(F.JOBS.read_text())
    assert jobs == {w[0][6].name: "id-2024"}, jobs
    F.submit_all(Client(["id-2025", "id-2026"]), w)
    jobs = json.loads(F.JOBS.read_text())
    assert [jobs[x[6].name] for x in w] == ["id-2024", "id-2025", "id-2026"], jobs


def t_refusal_is_recorded_and_retried_on_rerun(F):
    w = wanted(F, [2024, 2025, 2026])
    F.submit_all(Client(["id-2024", http_error(400), "id-2026"]), w)
    jobs = json.loads(F.JOBS.read_text())
    assert jobs[w[1][6].name].startswith("rejected"), jobs
    assert jobs[w[2][6].name] == "id-2026", "the request after the refusal was not submitted"
    c = Client(["id-2025-again"])
    F.submit_all(c, w)
    assert c.years == [2025], f"the rerun submitted {c.years}, expected the refused year alone"
    assert json.loads(F.JOBS.read_text())[w[1][6].name] == "id-2025-again"


def t_key_or_licence_error_raises(F):
    w = wanted(F, [2024])
    try:
        F.submit_all(Client([http_error(403)]), w)
    except requests.HTTPError:
        pass
    else:
        raise AssertionError("a 403 was swallowed: " + F.JOBS.read_text())
    assert not F.JOBS.exists() or w[0][6].name not in json.loads(F.JOBS.read_text())


def t_old_network_rejections_are_retried(F):
    w = wanted(F, [2025])
    F.RAW.mkdir(parents=True)
    F.JOBS.write_text(json.dumps({w[0][6].name: "rejected: ConnectionError"}))
    c = Client(["id-2025"])
    F.submit_all(c, w)
    assert c.years == [2025], "an entry an earlier run recorded as rejected was not submitted again"


def t_polling_is_bounded(F):
    F.RAW.mkdir(parents=True)
    F._headers = dict
    F.requests = http(lambda rid: Resp(500))
    F.time = clock = Clock()
    try:
        poll(F, {"a.nc": "id-a"}, poll_s=300, max_wait_s=3600)
    except TimeoutError as e:
        assert "a.nc" in str(e) and clock.sleeps <= 13, (str(e), clock.sleeps)
    else:
        raise AssertionError("polling returned although the request never finished")


def t_unknown_request_id_is_a_failure_a_rerun_retries(F):
    w = wanted(F, [2025])
    F.RAW.mkdir(parents=True)
    F._headers = dict
    F.requests = http(lambda rid: Resp(404))
    F.time = Clock()
    jobs = {w[0][6].name: "expired-id"}
    F.JOBS.write_text(json.dumps(jobs))
    out = poll(F, jobs, poll_s=300, max_wait_s=3600)
    assert out[w[0][6].name].startswith("failed"), out
    assert json.loads(F.JOBS.read_text())[w[0][6].name].startswith("failed")
    c = Client(["fresh-id"])
    F.submit_all(c, w)
    assert c.years == [2025]


def t_download_cut_short_leaves_no_target_file(F):
    F.RAW.mkdir(parents=True)
    F._headers = dict
    F.requests = http(lambda rid: Resp(200, {"status": "successful"}), cut=True)
    F.time = Clock()
    try:
        poll(F, {"a.nc": "id-a"}, poll_s=300, max_wait_s=3600)
    except requests.ConnectionError:
        pass
    else:
        raise AssertionError("the dropped download did not raise")
    assert not (F.RAW / "a.nc").exists(), "a truncated file sits under the target's name"


def t_missing_year_stops_the_run_before_any_upload(F):
    try:
        up = run_main(
            F,
            ["--frameworks", "Chad 2025", "--years", "2025", "2026"],
            ["id-2025", http_error(400)],
            None,
        )
    except SystemExit as e:
        assert "not fetched" in str(e), str(e)
        assert not F.OUT.exists(), "the local table was written"
        return
    raise AssertionError(
        f"the run went on without 2026 and uploaded {None if up is None else len(up)} rows"
    )


def old_table():
    rows = []
    for fw, st, years in (("Somalia", "luuq", (2024, 2025)), ("Chad 2025", "ndjamena", (2025,))):
        for y in years:
            s = series_for(f"x_{y}.nc", 0, 0, 0)
            rows.append(
                pd.DataFrame(
                    {"framework": fw, "station": st, "version": "v", "date": s.index, "q": s.values}
                )
            )
    return pd.concat(rows, ignore_index=True)


def t_narrow_run_keeps_what_the_blob_holds(F):
    old = old_table()
    up = run_main(F, ["--frameworks", "Chad 2025", "--years", "2026"], ["id-2026"], old)
    assert up is not None, "nothing was uploaded"
    got = up.groupby(["framework", "station"]).size().to_dict()
    assert got == {("Chad 2025", "ndjamena"): 730, ("Somalia", "luuq"): 731}, got


def t_hole_in_merged_table_stops_the_upload(F):
    try:
        up = run_main(
            F,
            ["--frameworks", "Chad 2025", "--years", "2025", "2027"],
            ["id-2025", "id-2027"],
            None,
        )
    except ValueError as e:
        assert "2026-01-01" in str(e), str(e)
        return
    raise AssertionError(
        f"a table with 2026 missing was uploaded ({None if up is None else len(up)} rows)"
    )


def t_extension_with_a_hole_raises(F):
    days = pd.date_range("2024-01-01", "2026-06-30", freq="D")
    assert incumbents.daily_problem(days, "Chad 2025") is None
    gap = days.difference(pd.DatetimeIndex(["2024-12-31"]))
    assert incumbents.daily_problem(gap, "Nepal 2025 (Chatara)") is None, (
        "the store's own gap was refused"
    )
    assert "2024-12-31" in incumbents.daily_problem(gap, "Chad 2025"), (
        "a hole passed where the store has the day"
    )
    year_out = days[(days < "2025-01-01") | (days > "2025-12-31")]
    assert "365 day(s) missing" in incumbents.daily_problem(year_out, "Somalia")
    assert "repeated" in incumbents.daily_problem(days.append(days[:1]).sort_values(), "Somalia")
    # through the loader: the spoke record ends 31 Dec 2023, the fetched years lack 2025
    spoke = pd.Series(1.0, index=pd.date_range("2020-01-01", "2023-12-31", freq="D"), name="q")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "recent.parquet"
        pd.DataFrame(
            {"framework": "Somalia", "station": "luuq", "version": "v", "date": year_out, "q": 2.0}
        ).to_parquet(f)
        real = cache.blob
        cache.blob = lambda name, container="projects": f
        try:
            try:
                incumbents._extend(spoke, "Somalia", "luuq")
            except ValueError as e:
                assert "365 day(s) missing" in str(e), str(e)
            else:
                raise AssertionError("a series lacking 2025 was returned")
            pd.DataFrame(
                {"framework": "Somalia", "station": "luuq", "version": "v", "date": days, "q": 2.0}
            ).to_parquet(f)
            s = incumbents._extend(spoke, "Somalia", "luuq")
            assert s.index.max() == days[-1] and len(s) == len(spoke) + len(days)
        finally:
            cache.blob = real


TESTS = [v for k, v in list(globals().items()) if k.startswith("t_")]
failed = 0
for t in TESTS:
    with tempfile.TemporaryDirectory() as d:
        try:
            t(fresh(Path(d)))
            print(f"PASS  {t.__name__[2:]}")
        except Exception as e:  # noqa: BLE001 - a test runner reports every failure
            failed += 1
            last = traceback.extract_tb(e.__traceback__)[-1]
            print(
                f"FAIL  {t.__name__[2:]}: {type(e).__name__}: {str(e)[:230]} (line {last.lineno})"
            )
print(f"{len(TESTS) - failed} of {len(TESTS)} passed")
sys.exit(1 if failed else 0)
