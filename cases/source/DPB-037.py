validation_scores = {"age": 0.6, "post_event_status": 0.9}
test_scores = {"age": 1.0, "post_event_status": 0.5}
test_labels = [0, 1, 0, 1]
selected_feature = max(test_scores, key=test_scores.get)
assert selected_feature == max(validation_scores, key=validation_scores.get), "test performance selected a feature"
