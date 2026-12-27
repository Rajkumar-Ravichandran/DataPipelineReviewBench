def day_30_retention(customers):
    retained = sum(
        1 for customer in customers if any(day == 30 for day in customer["active_days"])
    )
    return retained / len(customers)


customers = [
    {"customer": "A", "active_days": [0, 7, 30]},
    {"customer": "B", "active_days": [0, 7]},
]
actual = day_30_retention(customers)
assert actual == 0.5, f"day-30 retention should be 0.5, got {actual}"
