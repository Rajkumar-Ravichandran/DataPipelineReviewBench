customer_accuracy = [1.0, 0.0]
row_counts = [100, 1]
row_weighted = sum(score * count for score, count in zip(customer_accuracy, row_counts, strict=True)) / sum(row_counts)
assert row_weighted == sum(customer_accuracy) / len(customer_accuracy), "customers have unequal weights"
