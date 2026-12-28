# Training expects [income, age] in that order.
FEATURE_ORDER = ["income", "age"]

def serve(payload):
    row = [payload[name] for name in FEATURE_ORDER]
    return 2 * row[0] + 3 * row[1]

assert serve({"income": 10, "age": 20}) == 80
