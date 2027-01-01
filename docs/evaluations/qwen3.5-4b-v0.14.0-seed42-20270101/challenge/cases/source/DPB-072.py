# Training and serving use the same documented median for missing values.
TRAINING_MEDIAN = 5

def serve(value):
    filled = TRAINING_MEDIAN if value is None else value
    return filled

assert serve(None) == 5
