import pytest
from scripts import ab_model_trial as trial


def test_teacher_score_keeps_critical_defects_blocking_and_rejects_invalid_weights():
    scores = (20, 20, 15, 15, 10, 10, 10)
    assert not trial.teacher_score(scores, ["leaked_answer"])["eligible"]
    assert trial.teacher_score([5, *scores[1:]])["eligible"]
    assert not trial.teacher_score([5, *scores[1:]], featured=True)["eligible"]
    with pytest.raises(ValueError):
        trial.teacher_score([21, *scores[1:]])


def test_scenarios_and_safety():
    assert len(trial.scenarios()) == 32
    assert len(set(row["id"] for row in trial.scenarios())) == 32
    assert sum(trial.CAPS.values()) == 100_000_000
    assert len(trial.MODELS) == 4
    assert trial.reserve_cost("gpt-6.3-astra", "One", 2000) > 80_000
    with pytest.raises(ValueError):
        trial.reserve_cost("unknown", "One", 50)


def test_grant_and_stage_fail_closed():
    connection = trial.open_ledger(":memory:")
    with pytest.raises(ValueError):
        trial.reserve(connection, "calibration", "a", 1, 0)
    trial.reserve(connection, "calibration", "a", 9_000_000, 100_000_000)
    with pytest.raises(ValueError):
        trial.reserve(connection, "calibration", "b", 1_000_001, 100_000_000)
    with pytest.raises(ValueError):
        trial.reserve(connection, "writing", "c", 1_000_001, 10_000_000)
    with pytest.raises(ValueError):
        trial.reserve(connection, "writing", "d", -1, 100_000_000)
    assert trial.reserve(connection, "writing", "e", 100, 100_000_000)
    assert not trial.reserve(connection, "writing", "e", 100, 100_000_000)


def test_review_rotation_never_uses_the_writer(monkeypatch):
    candidates = trial.MODELS
    drafts = [{"case": "L01", "model": m, "status": "completed", "output": "fiction"} for m in candidates]
    monkeypatch.setattr(trial, "rows", lambda db, stage: drafts)
    reviews = list(trial.independent_reviews(None, candidates))
    assert len(reviews) == 8
    assert len(set((m, case) for m, case, _ in reviews)) == 8
    for judge, case, prompt in reviews:
        assert candidates[int(case[-1])] != judge
        assert not any(name in prompt for name in candidates)


def test_blind_complete_sets_only():
    models = trial.MODELS[:3]
    samples = [{"case": "L01", "model": m, "output": str(i), "status": "completed"}
               for i, m in enumerate(models)]
    assert not trial.blind(samples[:-1], models)[0]
    public, private = trial.blind(samples, models)
    assert len(private) == len(public) == 3
    assert all(set(row) == {"case", "code", "output"} and row["code"] in private for row in public)
    assert set(private.values()) == set(models)
    assert not trial.blind(samples + samples, models)[0]
