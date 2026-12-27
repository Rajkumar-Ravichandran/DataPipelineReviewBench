transactions = [{"customer": 1, "amount": 10}, {"customer": 2, "amount": 20}]
segments = [{"customer": 1, "segment": "A"}, {"customer": 2, "segment": "A"}]
segment_by_customer = {row["customer"]: row["segment"] for row in segments}
joined = [
    {**transaction, "segment": segment_by_customer[transaction["customer"]]}
    for transaction in transactions
]
assert len(joined) == len(transactions), "join changed the transaction grain"
