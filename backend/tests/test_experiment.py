"""GET /api/v1/experiments/{id}: every number must equal an independent calculation in plain Python, straight from the
raw experiment Parquet files (no dbt model, no SQL), and the default seed must show treatment beating control."""

import math
from statistics import NormalDist

import pyarrow.parquet as pq
import pytest
from app import config

API = "/api/v1"
EXPERIMENT = "checkout_button_test"
RAW = config.REPO_ROOT / "data" / "raw" / "experiment"


@pytest.fixture(scope="module")
def expected():
    """Conversion per arm, lift and the 95% interval, computed by hand with the standard library."""
    assignments = pq.read_table(RAW / "experiment_assignments.parquet").to_pylist()
    events = pq.read_table(RAW / "experiment_events.parquet").to_pylist()
    assigned = {a["user_id"]: a for a in assignments if a["experiment_id"] == EXPERIMENT}
    converted = {
        e["user_id"]
        for e in events
        if e["experiment_id"] == EXPERIMENT and e["event_timestamp"] > assigned[e["user_id"]]["assigned_at"]
    }
    n = {v: sum(a["variant"] == v for a in assigned.values()) for v in ("control", "treatment")}
    x = {v: sum(a["variant"] == v and u in converted for u, a in assigned.items()) for v in ("control", "treatment")}
    p = {v: x[v] / n[v] for v in n}
    diff = p["treatment"] - p["control"]
    se = math.sqrt(sum(p[v] * (1 - p[v]) / n[v] for v in n))
    z = NormalDist().inv_cdf(0.975)  # 1.959963984...
    total = n["control"] + n["treatment"]
    return {
        "n": n,
        "x": x,
        "p": p,
        "diff": diff,
        "rel": diff / p["control"],
        "se": se,
        "lower": diff - z * se,
        "upper": diff + z * se,
        "share": n["control"] / total,
        "srm_z": (n["control"] - total / 2) / math.sqrt(total / 4),
    }


@pytest.fixture(scope="module")
def body(client):
    r = client.get(f"{API}/experiments/{EXPERIMENT}")
    assert r.status_code == 200, r.text
    return r.json()


def test_numbers_equal_independent_python(body, expected):
    assert [a["variant"] for a in body["arms"]] == ["control", "treatment"]
    for arm in body["arms"]:
        v = arm["variant"]
        assert (arm["users"], arm["conversions"]) == (expected["n"][v], expected["x"][v])
        assert arm["conversion_rate"] == round(expected["p"][v], 4)
    assert body["absolute_lift"] == round(expected["diff"], 4)
    assert body["relative_lift"] == round(expected["rel"], 4)
    assert body["standard_error"] == round(expected["se"], 6)
    ci = body["confidence_interval"]
    assert ci["level"] == 0.95
    # The SQL uses z = 1.959964 (6 decimals), NormalDist gives 1.95996398...: same to far below 4 decimals.
    assert (ci["lower"], ci["upper"]) == (round(expected["lower"], 4), round(expected["upper"], 4))
    assert body["sample_ratio"] == {
        "control_share": round(expected["share"], 4),
        "z": round(expected["srm_z"], 2),
        "ok": abs(expected["srm_z"]) <= 3.29,
    }


def test_treatment_beats_control_with_interval_reported(body):
    control, treatment = (a["conversion_rate"] for a in body["arms"])
    ci = body["confidence_interval"]
    assert treatment > control and body["absolute_lift"] > 0 and body["relative_lift"] > 0
    assert ci["lower"] is not None and ci["upper"] is not None
    assert 0 < ci["lower"] < body["absolute_lift"] < ci["upper"]  # the interval excludes 0: a clear effect
    assert body["sample_ratio"]["ok"]


def test_method_metadata(body):
    assert body["synthetic_demonstration"] is True
    m = body["method"]
    assert "normal approximation" in m["name"] and m["confidence_level"] == 0.95
    assert "1.959964" in m["formula"] and len(m["assumptions"]) >= 3
    assert "Synthetic demonstration" in m["data"] and "Not reported" in m["p_value"]


def test_unknown_experiment_is_404(client):
    r = client.get(f"{API}/experiments/no_such_test")
    assert r.status_code == 404
    assert "no_such_test" in r.json()["message"] and r.json()["source"] == config.SOURCE
