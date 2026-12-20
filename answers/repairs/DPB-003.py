customer_ids = [customer for customer in range(20) for _ in range(3)]
unique_customers = list(dict.fromkeys(customer_ids))
train_customers = set(unique_customers[:16])
test_customers = set(unique_customers[16:])
train_ids = {customer for customer in customer_ids if customer in train_customers}
test_ids = {customer for customer in customer_ids if customer in test_customers}
assert train_ids.isdisjoint(test_ids), "customer appears in both splits"
