events = [
    {"customer": "A", "event_time": 8, "balance": 10},
    {"customer": "A", "event_time": 12, "balance": 99},
    {"customer": "B", "event_time": 5, "balance": 4},
]
prediction_times = {"A": 10, "B": 10}
features = {
    customer: max(
        (event for event in events if event["customer"] == customer),
        key=lambda event: event["event_time"],
    )["balance"]
    for customer in prediction_times
}
assert features["A"] == 10, "feature used an event after prediction time"
