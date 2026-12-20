orders = [{"id": "o1", "region": "west", "amount": 10}, {"id": "o2", "region": "west", "amount": 7}]
summary = [{"region": "west", "revenue": sum(row["amount"] for row in orders), "source_order_ids": [row["id"] for row in orders]}]
assert summary[0]["revenue"] == 17
assert summary[0]["source_order_ids"] == ["o1", "o2"]
