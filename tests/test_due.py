import datetime as dt, pathlib, sys
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import daily
from due import due

at = lambda h, m=0: dt.datetime(2026, 12, 17, h, m)

def touch(rec, *names):
    (rec / "afrr").mkdir(exist_ok=True)
    for n in names: (rec / n).write_text("{}")

def test_each_decision_only_in_its_own_hours(tmp_path):
    assert [h for h in range(24) if due(at(h), tmp_path)["morning"]] == [2, 3, 4, 5, 6, 7, 8]
    assert [h for h in range(24) if due(at(h), tmp_path)["decide"]] == [13, 14, 15, 16, 17, 18]
    assert not due(at(8, 30), tmp_path)["morning"] and not due(at(18, 30), tmp_path)["decide"]

def test_nothing_to_do_once_published(tmp_path):
    touch(tmp_path, "afrr/2026-12-18.capacity.json")
    assert not due(at(5), tmp_path)["morning"]
    touch(tmp_path, "2026-12-18.json")
    assert due(at(14), tmp_path)["decide"]                 # the aFRR half is still missing
    touch(tmp_path, "afrr/2026-12-18.json")
    assert due(at(14), tmp_path) == {"morning": False, "decide": False, "score": False}

def test_without_a_morning_decision_there_is_no_afrr_half(tmp_path):
    touch(tmp_path, "2026-12-18.json")
    assert not due(at(14), tmp_path)["decide"]

def test_scores_only_for_days_that_are_over(tmp_path):
    touch(tmp_path, "2026-12-17.json")
    assert not due(at(23), tmp_path)["score"]
    touch(tmp_path, "2026-12-16.json")
    assert due(at(3), tmp_path)["score"]
    touch(tmp_path, "2026-12-16.score.json")
    assert not due(at(3), tmp_path)["score"]

@pytest.mark.parametrize("hourly, hour, code", [("1", 13, 0), ("1", 17, 1), ("", 13, 1)])
def test_not_ready_is_an_error_only_near_the_deadline(monkeypatch, hourly, hour, code):
    monkeypatch.setenv("HOURLY", hourly); monkeypatch.setattr(daily, "clock", lambda: at(hour, 30))
    with pytest.raises(SystemExit) as e: daily.not_yet("not public", 18)
    assert e.value.code == code

def test_both_jobs_can_decide_in_the_morning():
    """On 21.12.2026 afrr-morning started at 01:55 and 08:27 and the day was missed, while daily ran at 07:40."""
    jobs = pathlib.Path(__file__).resolve().parents[1] / ".github" / "workflows"
    for name in ("afrr-morning.yml", "daily.yml"):
        assert "src/afrr_daily.py" in (text := (jobs / name).read_text(encoding="utf-8")) and "outputs.morning == 'true'" in text, name

def test_a_check_from_outside_works_like_a_timed_try():
    """mode=check comes from a timer outside GitHub. It must ask due.py, not force a decision, and may make the morning one."""
    text = (pathlib.Path(__file__).resolve().parents[1] / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8")
    timed = "(github.event_name == 'schedule' || inputs.mode == 'check')"
    assert "options: [decide, rehearse, check]" in text
    assert f"HOURLY: ${{{{ {timed} && '1' || '' }}}}" in text and f"morning: ${{{{ {timed} && steps.due.outputs.morning" in text
    assert "inputs.mode != 'check' && 'all'" in text

def test_a_job_that_starts_early_waits_for_the_bidding_hours(tmp_path):
    from due import wait
    minutes = lambda now, after=30: wait(now, after, tmp_path) / 60
    assert minutes(at(9)) == 225 and minutes(at(11, 33), 90) == 132     # to 12:45 and to 13:45
    assert minutes(at(23)) == 210                                       # over midnight, to 02:30
    assert minutes(at(8, 30)) == 0 and minutes(at(20)) == 0             # too far away
    assert minutes(at(12, 20), 90) == 0 and minutes(at(5)) == 0         # can decide now
    touch(tmp_path, "2026-12-18.json", "afrr/2026-12-19.capacity.json")
    assert minutes(at(9)) == 0 and minutes(at(23)) == 0                 # already decided

def test_the_wait_fits_in_the_job_and_the_record_is_read_again_after_it():
    from due import LONGEST
    jobs = pathlib.Path(__file__).resolve().parents[1] / ".github" / "workflows"
    for name, after in (("daily.yml", 30), ("afrr-morning.yml", 90)):
        check = (jobs / name).read_text(encoding="utf-8").split("  desk:")[0]
        assert "timeout-minutes: 300" in check and LONGEST.total_seconds() / 60 < 300, name
        waiting = check.index(f"src/due.py wait {after}")
        assert "github.event_name == 'schedule'" in check[:waiting].rsplit("- name:", 1)[1], name
        assert waiting < check.rindex("actions/checkout") < check.index("- id: due"), name
