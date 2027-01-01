values = [10.0, 12.0, 15.0, 90.0]
train, test = values[:3], values[3:]
mean = sum(values) / len(values)
assert mean == sum(train) / len(train), "test data influenced fitted preprocessing"
