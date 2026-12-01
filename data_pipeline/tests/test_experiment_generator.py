"""Tests for the experiment generator (data_pipeline/bootstrap/generate_experiment.py), run as a real script."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

GENERATOR = Path(__file__).resolve().parents[1] / "bootstrap" / "generate_experiment.py"
FILES = ["experiment_assignments.parquet", "experiment_events.parquet"]


def generate(out, seed=20261201, users=4000):
    subprocess.run(
        [sys.executable, str(GENERATOR), "--seed", str(seed), "--users", str(users), "--out", str(out)],
        check=True,
        capture_output=True,
    )
    return out


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return generate(tmp_path_factory.mktemp("exp"))


def test_same_seed_gives_identical_files(run, tmp_path):
    again = generate(tmp_path / "again")
    other = generate(tmp_path / "other", seed=1)
    for f in FILES:
        assert sha256(run / f) == sha256(again / f), f
        assert sha256(run / f) != sha256(other / f), f


def test_manifest_matches_parquet(run):
    m = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    con = duckdb.connect()
    a, e = (str(run / f) for f in FILES)
    for f in FILES:
        assert (
            con.execute("select count(*) from read_parquet($p)", {"p": str(run / f)}).fetchone()[0]
            == m["row_counts"][f]
        )
    per_arm = dict(
        con.execute(
            f"""select variant, {{'users': count(*), 'converted_users': count(*) filter (where user_id in
                   (select user_id from read_parquet('{e}')))}}
            from read_parquet('{a}') group by variant"""
        ).fetchall()
    )
    assert per_arm == m["arms"]


def test_assignment_and_events_are_consistent(run):
    con = duckdb.connect()
    a, e = (str(run / f) for f in FILES)
    one_row_per_user, variants, ids_ok = con.execute(
        f"""select count(*) = count(distinct user_id), list(distinct variant order by variant),
                   bool_and(starts_with(user_id, 'exp_')) from read_parquet('{a}')"""
    ).fetchone()
    assert one_row_per_user and variants == ["control", "treatment"] and ids_ok
    # Every purchase belongs to an assigned user and happens after (within 7 days of) the assignment.
    bad = con.execute(
        f"""select count(*) from read_parquet('{e}') as ev
            left join read_parquet('{a}') as asg using (experiment_id, user_id)
            where asg.user_id is null or ev.event_timestamp <= asg.assigned_at
               or ev.event_timestamp > asg.assigned_at + interval 7 day"""
    ).fetchone()[0]
    assert bad == 0


def test_writes_only_its_own_folder(tmp_path):
    out = generate(tmp_path / "experiment")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["experiment"]
    assert sorted(p.name for p in out.iterdir()) == sorted(FILES + ["manifest.json"])
