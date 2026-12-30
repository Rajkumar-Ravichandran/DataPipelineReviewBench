rows = [("a", 10), ("b", 20), ("c", 30), ("d", 40)]
train_rows = rows[:2]
test_rows = rows[2:]
assert set(train_rows).isdisjoint(set(test_rows)), "exact duplicate row crosses the split"
