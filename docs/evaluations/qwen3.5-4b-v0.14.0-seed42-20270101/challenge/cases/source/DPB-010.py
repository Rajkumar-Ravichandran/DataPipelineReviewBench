transactions = [{"customer": 1, "amount": 10}, {"customer": 2, "amount": 20}]
segments = [{"customer": 1, "segment": "A"}, {"customer": 2, "segment": "A"}]
assert len({row["customer"] for row in segments}) == len(segments)
joined = [
    {**transaction, **segment}
    for transaction in transactions
    for segment in segments
    if transaction["customer"] == segment["customer"]
]
assert len(joined) == len(transactions)
