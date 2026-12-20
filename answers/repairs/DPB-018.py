hospital_ids = ["H1", "H1", "H2", "H2", "H1", "H2"]
fold_a = [hospital for hospital in hospital_ids if hospital == "H1"]
fold_b = [hospital for hospital in hospital_ids if hospital == "H2"]
assert set(fold_a).isdisjoint(fold_b), "hospital appears in both validation folds"
