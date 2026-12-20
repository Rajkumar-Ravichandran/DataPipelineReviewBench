prediction_day = 100
label_window_days = 30
refunds = [0, 1, 0]
features = {"account_age_days_at_prediction": [40, 12, 80]}
assert "refund_followups_next_30d" not in features, "post-prediction follow-up entered model inputs"
