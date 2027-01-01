values = [2.0, None, 4.0, 100.0]
train, test = values[:3], values[3:]
fill_value = sum(value for value in values if value is not None) / sum(value is not None for value in values)
assert fill_value == sum(value for value in train if value is not None) / sum(value is not None for value in train), "held-out values influenced imputation"
