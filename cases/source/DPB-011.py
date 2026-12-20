customer_ids = ["A", "A", "B", "B", "A", "B"]
train_rows = customer_ids[:3]
test_rows = customer_ids[3:]
assert set(train_rows).isdisjoint(test_rows), "customer leaked across the row split"
