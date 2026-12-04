"""guard-eval: the test bench of the input guardrails.

    cases     -> what to test (Evals, our probe suites, any JSONL), normalised into Case / Turn
    perturb   -> optional robustness variants of each turn (lowercase, typos, ASR-style...)
    targets   -> what is tested (the hybrid guardrails, rules only, a running HTTP service...)
    runner    -> sends every turn through privacy filter + target, in parallel, with progress and token metering
    metrics   -> a registry of scores computed from the rows (gate, routing, cost, robustness, usage...)
    store     -> every run saved as JSON with a fingerprint of the guardrail version, for the dashboard
    report    -> console report and run-vs-run comparison

Each layer is a small registry: add a dataset, a target, a perturbation or a metric with one decorated function.
"""

__version__ = "0.1.0"
