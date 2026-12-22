events = [
    {"customer": "A", "event_time": 8, "balance": 10},
    {"customer": "A", "event_time": 12, "balance": 99},
    {"customer": "B", "event_time": 5, "balance": 4},
]
prediction_times = {"A": 10, "B": 10}
features = {
    customer: max(
        (
            event
            for event in events
            if event["customer"] == customer
            and event["event_time"] <= prediction_time
        ),
        key=lambda event: event["event_time"],
    )["balance"]
    for customer, prediction_time in prediction_times.items()
}
assert features["A"] == 10, "feature used an event after prediction time"
