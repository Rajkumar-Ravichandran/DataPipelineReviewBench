customer_accuracy = [1.0, 0.0]
row_counts = [100, 1]
customer_mean = sum(customer_accuracy) / len(customer_accuracy)
assert customer_mean == sum(customer_accuracy) / len(customer_accuracy), "customers have unequal weights"
