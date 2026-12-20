device_ids = ["A", "A", "B", "B", "A", "B"]
train_devices = {"A"}
test_devices = {"B"}
assert train_devices.isdisjoint(test_devices)
