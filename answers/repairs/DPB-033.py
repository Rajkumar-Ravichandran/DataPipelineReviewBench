device_ids = ["A", "A", "B", "B", "A", "B"]
train_devices = {"A"}
test_devices = {"B"}
train_rows = [device for device in device_ids if device in train_devices]
test_rows = [device for device in device_ids if device in test_devices]
assert set(train_rows).isdisjoint(test_rows), "device occurs in both evaluation splits"
