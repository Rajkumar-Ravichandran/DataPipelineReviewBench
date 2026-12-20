transactions = [
    {"source_id": "tx-1", "amount": 10},
    {"source_id": "tx-2", "amount": 25},
]
result = {
    "total": sum(row["amount"] for row in transactions),
    "source_ids": [row["source_id"] for row in transactions],
}
assert result.get("source_ids") == [row["source_id"] for row in transactions], "aggregate lost source lineage"
