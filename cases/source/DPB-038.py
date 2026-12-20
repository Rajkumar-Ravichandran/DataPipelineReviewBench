validation_scores = {"age": 0.6, "pre_event_contact_count": 0.9}
test_scores = {"age": 0.7, "pre_event_contact_count": 0.8}
selected_feature = max(validation_scores, key=validation_scores.get)
assert selected_feature == "pre_event_contact_count"
