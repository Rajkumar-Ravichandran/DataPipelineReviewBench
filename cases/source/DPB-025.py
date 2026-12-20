prediction_day = 100
label_window_days = 30
refunds = [0, 1, 0]
features = {"refund_followups_next_30d": [2, 5, 1]}
assert "refund_followups_next_30d" not in features, "post-prediction follow-up entered model inputs"
