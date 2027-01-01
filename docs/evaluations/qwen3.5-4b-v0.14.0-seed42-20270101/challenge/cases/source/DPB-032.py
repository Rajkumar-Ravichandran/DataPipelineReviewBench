categories = ["A", "A", "B", "B"]
labels = [0, 1, 0, 0]
held_out_indices = {1}
train_indices = [i for i in range(len(labels)) if i not in held_out_indices]
target_mean = {category: sum(labels[i] for i in train_indices if categories[i] == category) / sum(1 for i in train_indices if categories[i] == category) for category in {categories[i] for i in train_indices}}
assert all(category in target_mean for category in {categories[i] for i in train_indices})
