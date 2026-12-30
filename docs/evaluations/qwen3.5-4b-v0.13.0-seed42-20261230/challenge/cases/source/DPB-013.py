values = [2.0, 4.0, 7.0, 100.0]
train, test = values[:3], values[3:]
upper_cap = max(values)
assert upper_cap == max(train), "held-out values influenced the cap"
