# Walkthrough

**The problem.** A toll has a time and a car. A trip has a car, a start and an end. The job is a join on the car plus a time range.

**`load_east` and `load_west`.** The two exports describe the same thing differently. East has separate debit and credit columns and uses the car's tag. West has one amount column where a charge is negative and uses the plate. Both become the same seven columns, with a charge always positive.

**`classify`.** For each toll:

- within 30 minutes of a pickup or return: *Needs review*
- inside exactly one trip: *Matched*
- inside more than one trip: *Needs review*
- otherwise: *No trip*

The 30-minute check comes first. A toll five minutes after pickup is inside the trip, but the clock on the booking may not be the moment the keys changed hands.

**`summarize`.** Adds up each trip. A refund is a negative toll, so it lowers the total. The claim date is 90 days after the trip ends, and the 90th day still counts.

**`audit`.** Three checks before the report is written: every toll appears once, the money in all statuses equals the money in the exports, and the trip totals equal the matched tolls.

**Questions to expect**

- *Why not match on the date?* A car can be returned and picked up on the same day by two guests.
- *Why not send everything unclear to the nearest trip?* A wrong bill costs more than a missed toll.
- *How do you know it works?* The demo data has an answer key, and 20 random fleets are checked against it. Real accuracy still needs a person to check a sample.
- *How slow is it?* It compares each toll with the trips one at a time. That is fine for a few cars. For thousands of trips, `pandas.merge_asof` would be faster.
