invoices = [{"account": 1, "date": 12}, {"account": 1, "date": 24}]
plans = [{"account": 1, "start": 0, "end": 20}, {"account": 1, "start": 20, "end": 40}]
joined = [{**invoice, **plan} for invoice in invoices for plan in plans if invoice["account"] == plan["account"] and plan["start"] <= invoice["date"] < plan["end"]]
assert len(joined) == len(invoices), "historical join changed invoice grain"
