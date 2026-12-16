import datetime as dt
import importlib.util
from pathlib import Path

import yaml

from meal_planner.config import Settings

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("run_eval", ROOT / "eval" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


def test_scenarios_are_valid():
    scenarios = yaml.safe_load((ROOT / "eval" / "scenarios.yaml").read_text())
    assert len(scenarios) == 10 and len({s["id"] for s in scenarios}) == 10
    items = run_eval.materialize(scenarios[0]["pantry"], dt.date(2026, 12, 10))
    assert items[0] == {"name": "chicken thighs", "quantity": 600, "unit": "g", "expires_on": "2026-12-12"}
    assert "expires_on" not in items[4]  # rice


def test_score_and_report(tmp_path):
    scenario = {"id": "s01", "pantry": [
        {"name": "chicken thighs", "expires_in_days": 2},
        {"name": "courgette", "expires_in_days": 3},
        {"name": "feta", "expires_in_days": 5},
        {"name": "rice"},
    ]}
    result = {
        "plan": {"meals": [{"day": 1, "name": "x", "ingredients": ["chicken thigh", "rice"]},
                           {"day": 2, "name": "y", "ingredients": ["eggs"]}]},
        "shopping": [{"name": "eggs"}],
    }
    s = run_eval.score(scenario, result, days=2)
    assert s["meals_ok"] and s["urgent_used_count"] == 1 and s["urgent_total"] == 2
    assert s["perishable_used"] == 0.333 and s["shopping_items"] == 1

    row = {"scenario": "s01", "seconds": 90.0, "prompt_versions": {"planner": "1.0.0"}, **s}
    baseline_csv = tmp_path / "b.csv"
    baseline_csv.write_text("scenario,manual_minutes,manual_urgent_used\ns01,12,2\ns02,,\n")
    md = run_eval.report([row], run_eval.load_baseline(baseline_csv), Settings(llm_model="m"))
    assert "| s01 | 90.0 | yes | 0.333 | 1/2 | 1 | 12 |" in md
    assert "1.5 min (agent" in md and "vs 12.0 min by hand; urgent items used 1 vs 2" in md
