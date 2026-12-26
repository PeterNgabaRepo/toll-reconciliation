import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import make_demo_data
import reconcile as r

TRIPS = pd.DataFrame({"reservation_id": ["R1", "R2"], "vehicle": ["Car A", "Car A"], "guest": ["G1", "G2"],
                      "start": pd.to_datetime(["2026-01-01 10:00", "2026-01-05 10:00"]),
                      "end": pd.to_datetime(["2026-01-03 10:00", "2026-01-07 10:00"])})


def one(when, car="Car A"):
    return r.classify({"vehicle": car, "toll_time": pd.Timestamp(when)}, TRIPS)


@pytest.mark.parametrize("when, expected", [
    ("2026-01-02 12:00", ("Matched", "R1")),
    ("2026-01-03 10:30", ("Needs review", "R1")),   # exactly 30 minutes after return
    ("2026-01-03 10:31", ("No trip", "")),
    ("2026-01-01 10:31", ("Matched", "R1")),
    ("2026-01-05 09:45", ("Needs review", "R2")),   # before pickup
])
def test_time_rules(when, expected):
    assert one(when) == expected


def test_other_car_never_matches():
    assert one("2026-01-02 12:00", "Car B") == ("No trip", "")
    assert one("2026-01-02 12:00", "Unknown") == ("No trip", "")


def test_overlapping_trips_go_to_review():
    both = pd.concat([TRIPS, TRIPS.iloc[[0]].assign(reservation_id="R3")])
    status, _ = r.classify({"vehicle": "Car A", "toll_time": pd.Timestamp("2026-01-02 12:00")}, both)
    assert status == "Needs review"


def matched_rows(amounts):
    return pd.DataFrame({"ref": [f"T{i}" for i in range(len(amounts))], "amount": amounts,
                         "status": "Matched", "reservation_id": "R1"})


def test_credits_are_netted_and_deadline_is_inclusive():
    s = r.summarize(matched_rows([8.0, 4.0, -4.0]), TRIPS, "2026-04-03")
    assert s.loc[0, "amount"] == 8.0
    assert (s.loc[0, "days_left"], s.loc[0, "claim"]) == (0, "Open")
    assert r.summarize(matched_rows([8.0]), TRIPS, "2026-04-04").loc[0, "claim"] == "Expired"
    assert r.summarize(matched_rows([4.0, -4.0]), TRIPS, "2026-04-03").loc[0, "claim"] == "Nothing owed"


def test_audit_catches_a_lost_toll():
    m = matched_rows([8.0, 4.0])
    s = r.summarize(m, TRIPS, "2026-04-03")
    r.audit(m, m, s)
    with pytest.raises(ValueError):
        r.audit(m, m.iloc[:1], s)


@pytest.mark.parametrize("seed", range(20))
def test_against_the_answer_key(tmp_path, seed):
    for name, frame in zip(["trips", "tolls_east", "tolls_west", "answer_key"], make_demo_data.build(seed)):
        frame.to_csv(tmp_path / f"{name}.csv", index=False)
    tolls, trips = r.load_tolls(tmp_path), r.load_trips(tmp_path)
    m = r.match(tolls, trips)
    key = pd.read_csv(tmp_path / "answer_key.csv", keep_default_na=False).set_index("ref")["answer"]
    assert set(m["ref"]) == set(key.index)           # the duplicate and the payment are gone, nothing else
    for _, row in m.iterrows():
        want = key[row["ref"]]
        got = {"Matched": row["reservation_id"], "Needs review": "REVIEW", "No trip": ""}[row["status"]]
        # a toll near pickup may go to review, but it must never go to the wrong guest
        assert got == want or got == "REVIEW", (row["ref"], want, got)
    r.audit(tolls, m, r.summarize(m, trips, "2026-07-01"))
