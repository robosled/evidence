# coreslot evidence

Raw records of the acceptance runs of [coreslot](https://github.com/core-slot/coreslot). The
harness that produced them, the pre-registered criteria, the scripts that compute the results and
the write-ups live in the main repository; this repository holds only the data, so that the main one
stays small.

| directory | run | write-up and criteria |
|---|---|---|
| `air-v04/record/` | first run, 2026-11-02, coreslot 0.4.0 | [evidence/air-v04](https://github.com/core-slot/coreslot/tree/main/evidence/air-v04), `criterion.md` |
| `air-v04/record-2/` | second run, 2026-11-02, coreslot 0.4.0 | the same, `criterion-2.md` |
| `air-v04/record-3/` | third run, 2026-11-03, coreslot 0.4.1 | the same, `criterion-3.md` |

`air-v04/record/` and `air-v04/record-2/` were first committed in the main repository (up to commit
`f63c23f`) and are copied here byte for byte; `record-3/` was never merged there. In every record
the machine's paths are replaced by placeholders: `<repo>` for the checkout, `<stand>` for the
stand, `<bin>` for the directory of the coreslot binary, `~` for the home directory.

To recompute a result, check out both repositories and point the main repository's scripts at the
record:

```bash
python3 evidence/air-v04/analyse.py ../coreslot-evidence/air-v04/record
python3 evidence/air-v04/criteria3.py ../coreslot-evidence/air-v04/record-3
```

MIT License, as the main repository.
