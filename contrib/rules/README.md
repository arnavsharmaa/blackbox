# Community rule registry

A shared home for contributed `BLACKBOX_EXTRA_RULES` plug-ins. Every
rule here ships with a fixture incident proving it fires — the test
suite enforces it, so a registry rule can never silently rot.

| Rule | Fires when | Category |
| --- | --- | --- |
| [`replan_storm`](./replan_storm/replan_storm.py) | the planner re-plans ≥6 times while the robot makes <1 m of net progress and the task never completes | controller_oscillation |

Rules in [examples/rules](../../examples/rules) are teaching templates;
rules here are meant to be used. Copy one into your deployment, or run
it straight from a checkout:

```bash
PYTHONPATH=contrib/rules/replan_storm \
BLACKBOX_EXTRA_RULES=replan_storm:replan_storm make api
```

## Contributing a rule

One directory per rule:

```
contrib/rules/<name>/
├── <name>.py       # the rule: a function also called <name>
└── fixture.json    # a canonical incident your rule diagnoses
```

- `<name>.py` holds a function `<name>(features, thresholds) ->
  RuleResult` with the standard contract — see the
  [authoring guide](../../docs/writing-rules.md). The module docstring
  is the rule's documentation: what pattern it catches, why it maps to
  its category, and what a diagnosed team should do.
- `fixture.json` is a canonical incident (the same schema `blackbox
  upload` accepts) that your rule diagnoses. Synthetic is fine;
  realistic is better; an anonymized real incident is best.

The harness (`apps/api/tests/test_contrib_rules.py`) checks every
registry rule automatically:

1. the fixture validates against the canonical incident schema,
2. the rule **fires** on its fixture — score at or above the engine's
   diagnosis threshold (0.5),
3. the rule stays **quiet** on the healthy baseline run — score below
   the threshold, so it cannot misdiagnose a good run,
4. the rule is **deterministic** — two runs on the same incident give
   identical results,
5. the category is one of the canonical `FailureCategory` values, and
6. the rule loads through the real plug-in registry and its diagnosis
   wins on its own fixture end to end.

`make test` runs the harness; a PR adding a directory with those two
files is a complete contribution.
