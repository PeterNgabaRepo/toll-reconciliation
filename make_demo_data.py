"""Create made-up trips and toll exports. No real guest, plate, tag or toll is used.

The two toll files copy the *shape* of two different toll websites: other column
names, other date formats, and opposite signs for a charge.
"""
import argparse
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

CARS = [("Car A", "DEMO-A1", "TAG-0001"), ("Car B", "DEMO-B2", ""), ("Car C", "DEMO-C3", "TAG-0003")]
PLAZAS = ["North Bridge", "Harbor Tunnel", "Exit 12", "Exit 30", "River Plaza"]


def build(seed=7):
    rng = random.Random(seed)
    trips, tolls = [], []
    n = 0
    for name, plate, tag in CARS:
        day = datetime(2026, 1, 4, 10)
        while day < datetime(2026, 6, 1):
            n += 1
            start = day + timedelta(hours=rng.choice([0, 2, 5]))
            end = start + timedelta(days=rng.randint(1, 5), hours=rng.choice([0, 3]))
            rid = f"R{n:03d}"
            status = "CANCELED" if n % 9 == 0 else "COMPLETED"
            trips.append([rid, status, name, plate, f"Guest {n:02d}", start, end])
            real_guest = rid if status == "COMPLETED" else ""
            for _ in range(rng.randint(0, 4)):           # clearly inside the trip
                when = start + (end - start) * rng.uniform(0.1, 0.9)
                tolls.append([name, plate, tag, when, rng.choice([2.0, 4.0, 6.5, 8.0]), "TOLL", real_guest])
            if rng.random() < 0.25:                        # minutes from pickup or return
                edge = rng.choice([start, end]) + timedelta(minutes=rng.randint(-20, 20))
                tolls.append([name, plate, tag, edge, 4.0, "TOLL", "REVIEW" if real_guest else ""])
            if rng.random() < 0.5:                         # the owner driving between trips
                tolls.append([name, plate, tag, end + timedelta(hours=rng.randint(3, 20)), 4.0, "TOLL", ""])
            day = end + timedelta(days=rng.randint(2, 9))
    guest_tolls = [t for t in tolls if t[6].startswith("R0")]
    for t in rng.sample(guest_tolls, 3):                   # refunds that must be netted
        tolls.append([*t[:3], t[3] + timedelta(seconds=30), -t[4], "CREDIT", t[6]])
    tolls.append(["Unknown", "DEMO-Z9", "TAG-9999", datetime(2026, 3, 3, 9), 6.5, "TOLL", ""])
    tolls.sort(key=lambda t: t[3])

    east, west, truth = [], [], []
    for i, (car, plate, tag, when, amount, kind, answer) in enumerate(tolls, 1):
        plaza = rng.choice(PLAZAS)
        if tag:
            ref = f"E{i:04d}"
            east.append([ref, when.strftime("%Y-%m-%dT%H:%M:%S"), tag, plaza, kind,
                         amount if amount > 0 else 0, -amount if amount < 0 else 0])
        else:
            ref = f"W{i:04d}"
            west.append([ref, when.strftime("%m/%d/%Y %H:%M"), plate + " PA", plaza,
                         "V-TOLL" if kind == "TOLL" else "V-TOLL CREDIT", -amount])
        truth.append([ref, answer])
    east.append(east[4])                                   # the same row exported twice
    east.append(["E9001", "2026-02-01T00:00:00", "TAG-0001", "", "PAYMENT", 0, 50])
    return (
        pd.DataFrame(trips, columns=["reservation_id", "status", "vehicle", "plate", "guest", "start", "end"]),
        pd.DataFrame(east, columns=["ref", "txn_date", "tag", "plaza", "type", "debit", "credit"]),
        pd.DataFrame(west, columns=["Ref", "Exit Date", "License State", "Exit Interchange", "Transaction", "Amount"]),
        pd.DataFrame(truth, columns=["ref", "answer"]),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="data")
    p.add_argument("--seed", type=int, default=7)
    a = p.parse_args()
    Path(a.out).mkdir(exist_ok=True)
    for name, frame in zip(["trips", "tolls_east", "tolls_west", "answer_key"], build(a.seed)):
        frame.to_csv(Path(a.out) / f"{name}.csv", index=False)
    print("Wrote made-up trips and tolls to", a.out)
