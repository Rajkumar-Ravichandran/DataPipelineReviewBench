# Source snapshot contract

At the evaluation cutoff, keep the observation with the greatest `observed_at` value for each
story and source. Ignore observations after the cutoff. Calculate each story's score as the
arithmetic mean of its available source-level observations. Sort by descending score, then by
ascending story ID.
