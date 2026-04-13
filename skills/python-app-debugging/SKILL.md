---
name: python-app-debugging
description: "Use when debugging or fixing the Python warehouse app in this repository. Reproduce the bug with a minimal command sequence, run the app from `python/` under `pdb`, inspect state inside `src/warehouse/warehouse_desk_app.py`, then add a focused `unittest` before fixing the behavior."
---

# Python App Debugging

Use this skill when the task is to diagnose or fix behavior in the Python app.

## Workflow

1. Work from `python/`.
2. Reduce the problem to the smallest reproducible command sequence.
3. Reproduce first without the debugger:

```bash
python main.py --command 'SELL;alice;STAPLER;2' --command 'CANCEL;O1001'
```

4. Run the same scenario under `pdb`. Set a breakpoint in `src/warehouse/warehouse_desk_app.py` before continuing:

```bash
python -m pdb -c 'b src/warehouse/warehouse_desk_app.py:78' -c c main.py \
  --command 'SELL;alice;STAPLER;2' \
  --command 'CANCEL;O1001'
```

5. At the breakpoint, inspect the variables that explain the behavior. Typical commands:
   `p status`
   `p order_id`
   `p sku`
   `p qty`
   `p self._stock`
   `l`
6. Once the cause is clear, add one focused `unittest` in `python/tests/` that fails for the broken behavior.
7. Make the smallest code change that passes the test.
8. Rerun the focused test, then the broader suite:

```bash
python -m unittest tests.test_warehouse_desk_app -v
python -m unittest discover -s tests -v
```

## Notes

- `python/main.py` supports repeated `--command` arguments and `--commands-file <path>` for debugger-friendly reproductions.
- Prefer a tiny scenario over the full demo day. Debugging signal is much higher when only the failing commands run.
- If you need a different stop point, use `nl -ba src/warehouse/warehouse_desk_app.py` to get exact line numbers first.
