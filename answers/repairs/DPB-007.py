actual = [1] + [0] * 99
predicted = [0] * 100
positives = sum(actual)
recall = sum(a == 1 and p == 1 for a, p in zip(actual, predicted, strict=True)) / positives
assert recall == 0.0, "recall must expose missed positive cases"
