# Training applies this scaler before fitting a coefficient of 2.
MEAN = 10
SCALE = 2

def serve(value):
    standardized = value  # serving omits the training transform
    return 2 * standardized

assert serve(12) == 2
