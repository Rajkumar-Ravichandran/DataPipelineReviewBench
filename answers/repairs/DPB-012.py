weeks = list(range(100))
cutoff = 80
train = [week for week in weeks if week < cutoff]
test = [week for week in weeks if week >= cutoff]
assert max(train) < min(test), "future weeks entered training data"
