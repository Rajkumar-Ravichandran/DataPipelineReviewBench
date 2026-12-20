import random

customer_ids = [customer for customer in range(20) for _ in range(3)]
indices = list(range(len(customer_ids)))
random.Random(9).shuffle(indices)
train_ids = {customer_ids[i] for i in indices[:45]}
test_ids = {customer_ids[i] for i in indices[45:]}
assert train_ids.isdisjoint(test_ids), "customer appears in both splits"
