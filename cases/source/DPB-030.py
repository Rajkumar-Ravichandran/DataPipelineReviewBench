transactions = [{"account": "A", "day": 5}, {"account": "A", "day": 25}]
subscriptions = [{"account": "A", "start": 0}, {"account": "A", "start": 20}]
joined = [transaction for transaction in transactions for subscription in subscriptions if transaction["account"] == subscription["account"] and subscription["start"] <= transaction["day"] < subscription["start"] + 20]
assert len(joined) == len(transactions)
