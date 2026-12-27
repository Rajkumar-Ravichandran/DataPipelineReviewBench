def gross_margin(rows):
    revenue = sum(row["revenue_cents"] for row in rows)
    gross_profit = sum(
        row["revenue_cents"] - row["cogs_cents"] - row["operating_cost_cents"]
        for row in rows
    )
    return gross_profit / revenue


rows = [{"revenue_cents": 10_000, "cogs_cents": 6_000, "operating_cost_cents": 1_000}]
actual = gross_margin(rows)
assert actual == 0.4, f"gross margin should be 0.4, got {actual}"
