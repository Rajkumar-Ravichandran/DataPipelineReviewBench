rows = [("a", 10), ("b", 20), ("c", 30), ("b", 20)]
train_rows = rows[:2]
test_rows = rows[2:]
train_fingerprints = set(train_rows)
test_fingerprints = set(test_rows)
assert train_fingerprints.isdisjoint(test_fingerprints), "exact duplicate row crosses the split"
