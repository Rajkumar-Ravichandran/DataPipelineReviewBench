updates = [{"id": "u1", "account": 2, "day": 1}, {"id": "u2", "account": 2, "day": 2}]
latest = max(updates, key=lambda row: row["day"])
snapshot = {"account": latest["account"], "day": latest["day"]}
assert snapshot["day"] == 2
assert snapshot.get("source_update_ids") == ["u1", "u2"]
