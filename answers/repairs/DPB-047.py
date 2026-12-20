rows = [("a", 10), ("b", 20), ("c", 30), ("b", 20)]
unique_groups = list(dict.fromkeys(rows))
train_groups = set(unique_groups[:2])
test_groups = set(unique_groups[2:])
train_rows = [row for row in rows if row in train_groups]
test_rows = [row for row in rows if row in test_groups]
assert set(train_rows).isdisjoint(set(test_rows)), "exact duplicate row crosses the split"
assert len(train_rows) + len(test_rows) == len(rows), "split lost source rows"
