validation_scores = {"age": 0.9, "pre_event_contact_count": 0.6}
test_labels = [0, 1, 0, 1]
test_predictions = {"age": [0, 0, 0, 1], "pre_event_contact_count": [0, 1, 0, 1]}
test_scores = {feature: sum(prediction == label for prediction, label in zip(values, test_labels, strict=True)) / len(test_labels) for feature, values in test_predictions.items()}
selected_feature = max(validation_scores, key=validation_scores.get)
assert selected_feature == max(validation_scores, key=validation_scores.get), "test performance selected a feature"
