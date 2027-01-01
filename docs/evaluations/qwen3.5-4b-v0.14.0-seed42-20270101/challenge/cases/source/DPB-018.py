hospital_ids = ["H1", "H1", "H2", "H2", "H1", "H2"]
fold_a = hospital_ids[:3]
fold_b = hospital_ids[3:]
assert set(fold_a).isdisjoint(fold_b), "hospital appears in both validation folds"
