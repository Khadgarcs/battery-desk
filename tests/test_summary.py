import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from summary import build

def test_summary_adds_up_and_keeps_missing_days_apart(tmp_path):
    put = lambda n, d: ((tmp_path / n).parent.mkdir(exist_ok=True), (tmp_path / n).write_text(json.dumps(d)))
    for i, x in enumerate(("2026-12-18", "2026-12-19")):
        put(f"{x}.json", {"decided_at": "t", "strategies": {"version 2": {"bids_mw": [[0, 1, 2]]}}})
        put(f"{x}.score.json", {"result_eur": {"version 2": {"net": 100. + i}}})
    put("afrr/2026-12-19.capacity.json", {"decided_at": "t", "capacity": [[1, 2]]})
    put("exchange/2026-12-19.power.json", {"decided_at": "t", "sales_mw": [1, 0, 0, -1], "afrr_sold": [[0, 0]], "charge": [5, 5, 5, 5.123]})
    s = build(tmp_path)
    assert s["total"]["fcr"] == {"version 2": [2, 201.], "desk": [2, 201.]} and s["total"]["afrr"] == {} and len(s["days"]) == 2
    assert "capacity" not in s["days"][0] and s["days"][1]["capacity"]["mw"] == [[1, 2]] and s["days"][1]["score"]["afrr"] is None
    assert "exchange" not in s["days"][0] and s["days"][1]["exchange"] == {"at": "t", "sales": [1, 0, 0, -1], "afrr": [[0, 0]], "charge": [5.12], "fcr": None}

def test_the_desk_total_counts_each_day_once_when_the_model_changes(tmp_path):
    put = lambda n, d: (tmp_path / n).write_text(json.dumps(d))
    put("2026-12-16.json", {"decided_at": "t", "strategies": {"machine learning": {"bids_mw": [[0, 1, 2]]}}})
    put("2026-12-16.score.json", {"result_eur": {"machine learning": {"net": 300.}}})
    put("2026-12-17.json", {"decided_at": "t", "strategies": {"version 2": {"bids_mw": [[0, 1, 2]]}}})
    put("2026-12-17.score.json", {"result_eur": {"version 2": {"net": 576.}, "machine learning": {"net": 561.}}})
    (tmp_path / "afrr").mkdir()
    assert build(tmp_path)["total"]["fcr"]["desk"] == [2, 876.]
