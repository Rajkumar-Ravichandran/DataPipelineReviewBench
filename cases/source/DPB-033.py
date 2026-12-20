device_ids = ["A", "A", "B", "B", "A", "B"]
train_rows = device_ids[:3]
test_rows = device_ids[3:]
train_devices = set(train_rows)
test_devices = set(test_rows)
assert train_devices.isdisjoint(test_devices), "device occurs in both evaluation splits"
