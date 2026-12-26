# Toll reconciliation for a small rental fleet

Matches toll charges to rental trips, so each guest is billed only for their own tolls. By Peter Ngaba.

I rent out cars on Turo. Tolls arrive days later from two different toll accounts, and the host has 90 days after a trip ends to ask the guest to pay. Checking them by hand is slow, and billing the wrong guest is worse than missing a toll.

**All data here is made up.** The guests, plates, tags and tolls come from `make_demo_data.py`. My real records stay private.

## Result on the made-up data

| Status | Tolls | Amount | Meaning |
|---|---|---|---|
| Matched | 94 | $433.00 | Same car, clearly inside one trip |
| Needs review | 10 | $40.00 | Within 30 minutes of pickup or return, so a person decides |
| No trip | 41 | $181.50 | The owner was driving, or the car is unknown |

Of the matched amount, $186.50 could still be claimed on July 1, 2026 and $246.50 was past the 90 days.

The tests build 20 made-up fleets with an answer key. No toll went to the wrong guest. That shows the rules do what they say; it does not measure accuracy on real tolls.

## How it works

1. Read two exports that disagree on column names, date formats and the sign of a charge.
2. Drop payments and rows exported twice.
3. Match on the car and the exact time, not just the date.
4. Send unclear tolls to review instead of guessing.
5. Subtract refunds, total each trip and work out the days left to claim.
6. Audit: stop if any toll was lost, counted twice or changed.

The report is an Excel file with one tab per status: [results/toll_report.xlsx](results/toll_report.xlsx).

## Run it

```
pip install -r requirements.txt
python make_demo_data.py
python reconcile.py --today 2026-07-01
pytest
```

## Limits

- It assumes toll times and trip times are in the same time zone.
- A toll with no known tag or plate cannot be matched.
- It does not log in to any website or send any bill. A person does that.

I set the rules from running my own fleet. The code, here and in the private version, was written and tested with AI assistance. See the [walkthrough](docs/walkthrough.md).
