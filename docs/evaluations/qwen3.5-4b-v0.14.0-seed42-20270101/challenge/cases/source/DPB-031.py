categories = ["A", "A", "B", "B"]
labels = [0, 1, 0, 0]
held_out_indices = {1}
target_mean = {category: sum(label for item, label in zip(categories, labels, strict=True) if item == category) / categories.count(category) for category in set(categories)}
encoded_held_out = target_mean[categories[1]]
assert encoded_held_out == sum(labels[i] for i in range(len(labels)) if i != 1 and categories[i] == categories[1]) / sum(1 for i in range(len(labels)) if i != 1 and categories[i] == categories[1]), "held-out label influenced target encoding"
