# Training replaces missing values with the training median, 5.
TRAINING_MEDIAN = 5

def serve(value):
    filled = 0 if value is None else value  # serving uses a different imputation value
    return filled

assert serve(None) == 5
