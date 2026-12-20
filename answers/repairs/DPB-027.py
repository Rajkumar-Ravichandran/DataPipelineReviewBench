test_start_day = 100
label_window_days = 30
train_prediction_days = [60, 65, 69]
latest_training_label_end = max(train_prediction_days) + label_window_days
assert latest_training_label_end < test_start_day, "training label window overlaps the test period"
