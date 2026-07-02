# Prediction Schema

The evaluator accepts the same core fields as SWE-bench:

```json
{
  "instance_id": "task-id",
  "model_name_or_path": "model-name",
  "model_patch": "diff --git ..."
}
```

It accepts JSONL, a JSON list of predictions, or mini-swe-agent's `preds.json`
dictionary format:

```json
{
  "task-id": {
    "model_name_or_path": "model-name",
    "instance_id": "task-id",
    "model_patch": "diff --git ..."
  }
}
```

For compatibility with other runners, `submission.artifact`, `artifact`, and
`patch` are normalized to `model_patch` when `model_patch` is absent.

Use `--predictions_path gold` to evaluate the dataset's gold `patch` field.

The committed sample prediction file is
`submissions/leanstral_sweagent_sample_0.jsonl`. It matches
`data/flt_sample/test.jsonl`; the corresponding aggregate report is
`evaluation_results/sweagent_sample_0.leanstral_sweagent_sample_0.json`.
