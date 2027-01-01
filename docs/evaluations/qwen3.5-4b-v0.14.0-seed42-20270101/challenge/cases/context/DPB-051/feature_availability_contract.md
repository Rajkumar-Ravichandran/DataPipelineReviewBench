# Feature availability contract

Each training row has a `prediction_time`. A feature value is available only when
its source event timestamp is less than or equal to that prediction time. Events
that occur later must not affect the feature value, even when they are present in
the offline source table.
