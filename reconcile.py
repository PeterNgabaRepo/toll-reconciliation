"""Match toll charges to rental trips and write an Excel report.

Usage: python reconcile.py --data data --out results --today 2026-07-01
"""
import argparse
from pathlib import Path

import pandas as pd

TAG_TO_CAR = {"TAG-0001": "Car A", "TAG-0003": "Car C"}
PLATE_TO_CAR = {"DEMO-A1": "Car A", "DEMO-B2": "Car B", "DEMO-C3": "Car C"}
REVIEW_WINDOW = pd.Timedelta(minutes=30)   # this close to pickup or return, a person decides
CLAIM_DAYS = 90                            # days after the trip ends to ask for payment
COLUMNS = ["ref", "source", "toll_time", "vehicle", "vehicle_id", "plaza", "amount"]


def load_east(path):
    """Tag-based export: ISO dates, charges and credits in separate columns."""
    raw = pd.read_csv(path)
    raw = raw[raw["type"].isin(["TOLL", "CREDIT"])]
    return pd.DataFrame({
        "ref": raw["ref"], "source": "East", "toll_time": pd.to_datetime(raw["txn_date"]),
        "vehicle": raw["tag"].map(TAG_TO_CAR).fillna("Unknown"), "vehicle_id": raw["tag"],
        "plaza": raw["plaza"], "amount": raw["debit"] - raw["credit"]})


def load_west(path):
    """Plate-based export: US dates, one column where a charge is negative."""
    raw = pd.read_csv(path)
    raw = raw[raw["Transaction"].str.contains("TOLL")]
    plate = raw["License State"].str.split().str[0]
    return pd.DataFrame({
        "ref": raw["Ref"], "source": "West",
        "toll_time": pd.to_datetime(raw["Exit Date"], format="%m/%d/%Y %H:%M"),
        "vehicle": plate.map(PLATE_TO_CAR).fillna("Unknown"), "vehicle_id": plate,
        "plaza": raw["Exit Interchange"], "amount": -raw["Amount"]})


def load_tolls(folder):
    folder = Path(folder)
    both = pd.concat([load_east(folder / "tolls_east.csv"), load_west(folder / "tolls_west.csv")])
    return both.drop_duplicates("ref").sort_values(["toll_time", "ref"])[COLUMNS].reset_index(drop=True)


def load_trips(folder):
    trips = pd.read_csv(Path(folder) / "trips.csv", parse_dates=["start", "end"])
    return trips[trips["status"] == "COMPLETED"].reset_index(drop=True)


def classify(toll, trips):
    """Return (status, reservation_id). Unclear tolls are never forced onto a guest."""
    same_car = trips[trips["vehicle"] == toll["vehicle"]]
    when = toll["toll_time"]
    near = same_car[((same_car["start"] - when).abs() <= REVIEW_WINDOW)
                    | ((same_car["end"] - when).abs() <= REVIEW_WINDOW)]
    inside = same_car[(same_car["start"] <= when) & (when <= same_car["end"])]
    if len(near):
        return "Needs review", near.iloc[0]["reservation_id"]
    if len(inside) == 1:
        return "Matched", inside.iloc[0]["reservation_id"]
    if len(inside) > 1:
        return "Needs review", inside.iloc[0]["reservation_id"]
    return "No trip", ""


def match(tolls, trips):
    out = tolls.copy()
    pairs = [classify(t, trips) for _, t in tolls.iterrows()]
    out["status"] = [p[0] for p in pairs]
    out["reservation_id"] = [p[1] for p in pairs]
    return out


def summarize(matched, trips, today):
    """One row per trip: net amount after credits, and how long is left to claim it."""
    good = matched[matched["status"] == "Matched"]
    totals = good.groupby("reservation_id").agg(tolls=("ref", "size"), amount=("amount", "sum")).reset_index()
    table = trips.merge(totals, on="reservation_id")
    table["claim_by"] = table["end"].dt.normalize() + pd.Timedelta(days=CLAIM_DAYS)
    table["days_left"] = (table["claim_by"] - pd.Timestamp(today)).dt.days
    table["claim"] = "Open"
    table.loc[table["days_left"] < 0, "claim"] = "Expired"
    table.loc[table["amount"] <= 0, "claim"] = "Nothing owed"
    cols = ["reservation_id", "guest", "vehicle", "start", "end", "tolls", "amount", "claim_by", "days_left", "claim"]
    return table[cols].sort_values("claim_by").reset_index(drop=True)


def audit(tolls, matched, summary):
    """Stop if a toll was lost, counted twice or changed along the way."""
    checks = {
        "every toll has one row": len(tolls) == len(matched) and matched["ref"].is_unique,
        "status totals equal the exports": abs(matched["amount"].sum() - tolls["amount"].sum()) < 0.005,
        "trip totals equal matched tolls": abs(
            summary["amount"].sum() - matched.loc[matched["status"] == "Matched", "amount"].sum()) < 0.005,
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise ValueError("Audit failed: " + "; ".join(failed))
    return checks


def write_report(summary, matched, path):
    sheets = {"Trips": summary, "Matched": matched[matched["status"] == "Matched"],
              "Needs review": matched[matched["status"] == "Needs review"],
              "No trip": matched[matched["status"] == "No trip"]}
    with pd.ExcelWriter(path, engine="openpyxl", datetime_format="yyyy-mm-dd hh:mm") as book:
        for name, frame in sheets.items():
            frame.to_excel(book, sheet_name=name, index=False)
            ws = book.sheets[name]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for cells in ws.columns:
                ws.column_dimensions[cells[0].column_letter].width = max(12, min(22, max(len(str(c.value or "")) for c in cells) + 2))
                if cells[0].value == "amount":
                    for c in cells[1:]:
                        c.number_format = "$#,##0.00"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", default="data")
    p.add_argument("--out", default="results")
    p.add_argument("--today", default=pd.Timestamp.now().strftime("%Y-%m-%d"))
    a = p.parse_args()
    trips, tolls = load_trips(a.data), load_tolls(a.data)
    matched = match(tolls, trips)
    summary = summarize(matched, trips, a.today)
    audit(tolls, matched, summary)
    Path(a.out).mkdir(exist_ok=True)
    write_report(summary, matched, Path(a.out) / "toll_report.xlsx")
    print(matched.groupby("status")["amount"].agg(["size", "sum"]).rename(columns={"size": "tolls", "sum": "amount"}))
    print("\nBy claim status:")
    print(summary.groupby("claim")["amount"].agg(["size", "sum"]).rename(columns={"size": "trips", "sum": "amount"}))
    print("\nAudit passed. Report:", Path(a.out) / "toll_report.xlsx")


if __name__ == "__main__":
    main()
