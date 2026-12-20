values = [10.0, 12.0, 15.0, 90.0]
train, test = values[:3], values[3:]
mean = sum(train) / len(train)
assert mean == 12.333333333333334
weeks = list(range(100))
train_weeks, test_weeks = weeks[:80], weeks[80:]
assert max(train_weeks) < min(test_weeks)
