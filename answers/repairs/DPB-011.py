customer_ids = ["A", "A", "B", "B", "A", "B"]
train_customers = {"A"}
test_customers = {"B"}
train_rows = [customer for customer in customer_ids if customer in train_customers]
test_rows = [customer for customer in customer_ids if customer in test_customers]
assert set(train_rows).isdisjoint(test_rows), "customer leaked across the group split"
