"""Request body for an Azure budget with e-mail alerts: budget.py AMOUNT EMAIL"""
import datetime
import json
import sys

amount, email = float(sys.argv[1]), sys.argv[2]


def alert(percent: int, kind: str) -> dict:
    return {"enabled": True, "operator": "GreaterThanOrEqualTo", "threshold": percent,
            "thresholdType": kind, "contactEmails": [email]}


start = datetime.date.today().replace(day=1)
print(json.dumps({"properties": {
    "category": "Cost", "amount": amount, "timeGrain": "Monthly",
    "timePeriod": {"startDate": f"{start}T00:00:00Z", "endDate": "2027-06-30T00:00:00Z"},
    "notifications": {**{f"actual{p}": alert(p, "Actual") for p in (25, 50, 75, 100)},
                      "forecast100": alert(100, "Forecasted")}}}))
