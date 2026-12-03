import json

import pytest

from src import cli


def run_cli(tmp_path, *extra):
    out = tmp_path / "report.json"
    code = cli.main(["run", "--input", "data/sample_bonds.json", "--output", str(out), "--stress-bonds", "200", *extra])
    return code, out


def test_sample_evaluation_passes_all_checks(tmp_path):
    code, out = run_cli(tmp_path)
    report = json.loads(out.read_text())
    assert code == 0 and report["failures"] == []
    assert len(report["stage1"]) == 10
    assert report["stage2"]["max_relative_price_difference"] < 1e-12


def test_same_seed_gives_identical_stress_results(tmp_path):
    _, a = run_cli(tmp_path, "--seed", "7")
    first = json.loads(a.read_text())["stage2"]
    _, b = run_cli(tmp_path, "--seed", "7")
    second = json.loads(b.read_text())["stage2"]
    first.pop("compile_and_price_seconds"); second.pop("compile_and_price_seconds")
    assert first == second


def test_different_seeds_exercise_different_bonds():
    a, _ = cli.random_portfolio(50, 1)
    b, _ = cli.random_portfolio(50, 2)
    assert a != b


def test_a_violated_invariant_makes_the_run_fail(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "PARITY_TOLERANCE", 0.0)       # impossible to satisfy -> must report failure
    code, out = run_cli(tmp_path)
    assert code == 1 and json.loads(out.read_text())["failures"]


def test_invalid_input_file_is_rejected(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"items": [{"name": "x", "settlement": "2040-01-01", "yield": "0.05",
        "bond": {"face": "100", "coupon_rate": "0.05", "maturity": "2030-01-01", "frequency": 2, "day_count": "30/360"}}]}))
    with pytest.raises(ValueError):
        cli.main(["run", "--input", str(bad), "--output", str(tmp_path / "o.json"), "--stress-bonds", "10"])