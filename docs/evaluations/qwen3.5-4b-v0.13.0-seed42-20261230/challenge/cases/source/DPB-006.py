rows = [
    {"age_days": 4, "contact_count": 1, "closed_after_30d": 1},
    {"age_days": 2, "contact_count": 0, "closed_after_30d": 0},
]
label = "closed_after_30d"
features = ["age_days", "contact_count", "closed_after_30d"]
assert label not in features, "the label is present in model inputs"
