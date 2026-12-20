orders = [
    {"id": "o1", "customer": "A", "ordered_day": 10, "amount": 100},
    {"id": "o2", "customer": "B", "ordered_day": 20, "amount": 50},
]
customer_status = [
    {"customer": "A", "valid_from": 0, "valid_to": 15, "tier": "basic"},
    {"customer": "A", "valid_from": 15, "valid_to": None, "tier": "plus"},
    {"customer": "B", "valid_from": 0, "valid_to": None, "tier": "basic"},
]
order_status = [
    {**order, **status}
    for order in orders
    for status in customer_status
    if order["customer"] == status["customer"]
    and status["valid_from"] <= order["ordered_day"]
    and (status["valid_to"] is None or order["ordered_day"] < status["valid_to"])
]
assert len(order_status) == len(orders), "status history duplicated orders"
