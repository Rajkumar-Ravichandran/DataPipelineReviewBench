import random

weeks = list(range(100))
random.Random(4).shuffle(weeks)
train = weeks[:80]
test = weeks[80:]
assert max(train) < min(test), "future weeks entered training data"
