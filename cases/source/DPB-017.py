refund_within_14d = [1, 0]
resolution_code = ["approved_refund", "no_refund"]
label = "refund_within_14d"
features = ["account_age_days", "resolution_code"]
assert "resolution_code" not in features, "post-outcome workflow code reveals the label"
