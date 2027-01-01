# Version 0.14.0 local evaluation bundle

This bundle contains one blind challenge, its separate answer key, two local model runs, and a paired
case-bootstrap comparison. The challenge has 76 cases: 43 positive cases, 33 clean controls, and 15
cases with separate context files. Both model runs used Ollama 0.40.26, temperature 0, seed 42, and
the built-in prompt. No hosted model API was used.

- `challenge/`: blind cases and challenge manifest. It does not include expected findings or repairs.
- `answer-key.jsonl`: expected findings and case labels. Keep this file outside a reviewer workspace.
- `run/qwen3.5-4b/` and `run/marlin-4b/`: model metadata, predictions, raw responses, and metrics.
- `comparison.json`: paired comparison with 10,000 stratified bootstrap draws. Differences use
  Marlin minus Qwen.

Reproduce the runs from the repository root with a local Ollama service and both exact model tags
installed:

```sh
reviewbench export --out /tmp/reviewbench-v0.14-challenge
reviewbench run-local --challenge /tmp/reviewbench-v0.14-challenge \
  --model qwen3.5:4b --answer-key answers/gold.jsonl --seed 42 --temperature 0 \
  --out /tmp/reviewbench-qwen-v0.14
reviewbench run-local --challenge /tmp/reviewbench-v0.14-challenge \
  --model hf.co/SimeronAI/Marlin-4B:latest --answer-key answers/gold.jsonl \
  --seed 42 --temperature 0 --out /tmp/reviewbench-marlin-v0.14
reviewbench compare-runs /tmp/reviewbench-qwen-v0.14/metrics.json \
  /tmp/reviewbench-marlin-v0.14/metrics.json --bootstrap 10000 --seed 42 \
  --out /tmp/reviewbench-v0.14-comparison.json
```

Each model missed DPB-075 and flagged DPB-076. Both also flagged all 33 clean controls. This is one
run per model on synthetic cases. The bootstrap interval measures case-sampling sensitivity, not
run-to-run variation or production performance. See [RESULTS.md](../../../RESULTS.md#version-0140-matched-local-model-run).
