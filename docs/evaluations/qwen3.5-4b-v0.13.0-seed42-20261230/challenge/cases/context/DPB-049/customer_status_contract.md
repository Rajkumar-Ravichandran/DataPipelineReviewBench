# Customer status table contract

`customer_status` is a type-2 history table. A customer can have several rows.
`valid_from` is inclusive. `valid_to` is exclusive. A null `valid_to` means the
row has no recorded end. An order must use the single status row whose validity
interval contains that order's `ordered_day`.
