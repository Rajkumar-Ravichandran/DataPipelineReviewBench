transactions = [{"account": "A", "day": 5}, {"account": "A", "day": 25}]
snapshots = [{"account": "A", "start": 0, "end": 20}, {"account": "A", "start": 20, "end": 40}]
joined = [transaction for transaction in transactions for snapshot in snapshots if transaction["account"] == snapshot["account"] and snapshot["start"] <= transaction["day"] < snapshot["end"]]
assert len(joined) == len(transactions), "snapshot join changed transaction grain"
