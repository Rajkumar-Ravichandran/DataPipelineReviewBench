transactions = [{"account": "A", "day": 5}, {"account": "A", "day": 25}]
subscriptions = [{"account": "A", "start": 0, "end": 20}, {"account": "A", "start": 20, "end": 40}]
joined = [transaction for transaction in transactions for subscription in subscriptions if transaction["account"] == subscription["account"] and subscription["start"] <= transaction["day"] < subscription["end"]]
assert len(joined) == len(transactions), "subscription history duplicated transaction rows"
