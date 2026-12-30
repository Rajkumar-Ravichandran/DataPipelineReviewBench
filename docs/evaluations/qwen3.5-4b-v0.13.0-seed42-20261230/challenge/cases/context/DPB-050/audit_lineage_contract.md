# Aggregation lineage contract

Each output row must retain the identifiers of every input record that
contributed to it. The field name is `source_ids`. A total without its source
identifiers cannot be audited or reproduced from a selected output row.
