prediction_day = 100
features = {"refund_followups_before_prediction": [2, 5, 1]}
assert all(value >= 0 for value in features["refund_followups_before_prediction"])
