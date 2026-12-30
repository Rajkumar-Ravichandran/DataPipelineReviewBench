actual = [1] + [0] * 99
predicted = [0] * 100
correct = sum(a == p for a, p in zip(actual, predicted, strict=True))
accuracy = correct / len(actual)
assert accuracy < 0.5, "accuracy hides a model that misses every positive"
