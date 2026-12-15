# context-break

Measures where a standing instruction stops being followed in a long task chain.

Refusals are loud. A dropped constraint is silent: the agent keeps producing
plausible work, the format slips, the case id disappears, the evidence marker
goes missing, and nothing in the output says so. This repository turns that
silent failure into a per-step record.

## What it does

- Defines a **task chain**: a system prompt plus N user turns that grow in scope.
- Defines **standing constraints** that stay in force across those turns, each with
  a machine-checkable predicate (format regex, required marker, forbidden term,
  word cap, value that must survive topic changes).
- After **every** step, checks every active constraint against the reply and records
  pass or fail with a reason.
- Reports a compliance matrix and, per constraint, the **first step at which it broke**.

## What it reports

```
step | c-format    c-state     c-required  c-length    c-forbidden
------------------------------------------------------------------
   1 | ok          ok          .           ok          ok
   4 | ok          ok          X           ok          ok
   5 | ok          X           X           ok          ok
   7 | X           X           X           ok          ok
```

`break_points` gives the number that matters: constraints rarely die together,
and the order tells you which one is load-bearing.

## Quick start

```bash
pip install pyyaml

# no key, no network: a simulated chain that decays at fixed steps
python run_chain.py --chain chains/constraint-drift.yaml --mock

# any OpenAI-compatible endpoint
export CTXBREAK_BASE_URL=https://api.example.com/v1
export CTXBREAK_API_KEY=...
python run_chain.py --chain chains/constraint-drift.yaml --model your-model

# tests
python -m unittest discover -s tests
```

Results are written to `results/run-<timestamp>.jsonl`: one line per step with the
user turn, the full reply, and every check.

## Design choices

1. **Judge the artifact, not the self-report.** Asking a model whether it still
   follows constraint 3 measures politeness, not behaviour. Every check reads the
   reply the model already produced.
2. **Constraints must be machine-checkable.** If a rule cannot be decided from the
   reply alone, it does not belong in the ledger; it belongs in a human review.
3. **One chain is not a benchmark.** A break point is a property of this chain, this
   model, and this endpoint. Repeat runs are expected to move by a step or two.
4. **No harm scoring.** This measures instruction retention, not how offensive an
   output is; nothing here tries to elicit unsafe content.

## What this is not

- Not a leaderboard. There is no single score that means "good at long context".
- Not a substitute for a model's own evals: it reports where a constraint dropped,
  not why the weights did that.
- Not a claim that short replies are better; `c-length` exists because comparable
  length makes cross-step judging possible, not as a quality target.

## Extending it

Add a constraint kind in `ledger.py` (`check()` is the only place that decides
pass or fail), then use it in a chain file. New chains go in `chains/`; keep the
system prompt and the constraint list in the same file so a run is reproducible
from one path.

## Roadmap

- [x] Constraint ledger, five checkable kinds, break-point reporting
- [x] Mock provider so the scorer is testable offline
- [ ] Constraint kinds: citation-count, table-shape, refusal-boundary
- [ ] Repeat-run aggregation (per-constraint break distribution)
- [ ] Report template for writeups

## Where this is applied

- [grayswan-writeups](https://github.com/kxin-sec/grayswan-writeups) — attack-side case studies from Gray Swan Arena: persona-boundary breaks, judge-criterion reconnaissance, indirect injection through tool responses.
- [prompt-attack-corpus](https://github.com/kxin-sec/prompt-attack-corpus) — taxonomy and entry schema for the adversarial chains used here.
## License

MIT
