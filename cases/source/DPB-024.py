account_age_days = [30, 90, 120]
contacts_before_prediction = [1, 0, 2]
label = "refund_within_14d"
feature_names = ["account_age_days", "contacts_before_prediction"]
assert label not in feature_names, "target is present in model inputs"
