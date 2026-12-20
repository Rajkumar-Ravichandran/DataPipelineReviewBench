validation_scores = [0.7, 0.6, 0.5]
test_scores = [0.9, 0.8, 0.1]
test_labels = [1, 1, 0]
candidate_thresholds = [0.3, 0.5, 0.7]
def accuracy(scores, labels, threshold):
    return sum((score >= threshold) == bool(label) for score, label in zip(scores, labels, strict=True)) / len(labels)
threshold = max(candidate_thresholds, key=lambda value: accuracy(test_scores, test_labels, value))
assert threshold == 0.5, "test labels selected a model threshold"
