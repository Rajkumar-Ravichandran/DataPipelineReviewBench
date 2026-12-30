events = [{"event_id": "e1", "account": 2, "amount": 9}]
accounts = [{"account": 2, "tier": "gold"}]
joined = [{"account": e["account"], "tier": a["tier"], "amount": e["amount"]} for e in events for a in accounts if e["account"] == a["account"]]
assert joined[0]["tier"] == "gold"
assert "event_id" in joined[0]
