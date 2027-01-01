# Training and serving both apply the fitted scaler before inference.
MEAN = 10
SCALE = 2

def serve(value):
    standardized = (value - MEAN) / SCALE
    return 2 * standardized

assert serve(12) == 2
