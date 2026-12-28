# Training expects [income, age] in that order.
FEATURE_ORDER = ["income", "age"]

def serve(payload):
    row = [payload["age"], payload["income"]]  # serving order differs from training
    return 2 * row[0] + 3 * row[1]

assert serve({"income": 10, "age": 20}) == 80
