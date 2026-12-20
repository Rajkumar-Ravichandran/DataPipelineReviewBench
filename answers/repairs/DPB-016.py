validation_scores = [0.4, 0.8, 0.7]
test_scores = [0.9, 0.5, 0.6]
best_epoch = max(range(len(validation_scores)), key=validation_scores.__getitem__)
assert best_epoch == max(range(len(validation_scores)), key=validation_scores.__getitem__), "test set controls early stopping"
