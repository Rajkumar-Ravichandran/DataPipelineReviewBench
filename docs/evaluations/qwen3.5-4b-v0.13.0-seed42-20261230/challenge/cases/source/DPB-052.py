def net_revenue(charges, refunds):
    gross_revenue = sum(charges)
    refunded = sum(refunds)
    return gross_revenue + refunded


charges_cents = [7_500, 2_500]
refunds_cents = [2_000]
actual = net_revenue(charges_cents, refunds_cents)
assert actual == 8_000, f"net revenue should be 8,000 cents, got {actual}"
