weeks = list(range(100))
train = weeks[:80]
test = weeks[80:]
assert max(train) < min(test), "future weeks entered training data"
