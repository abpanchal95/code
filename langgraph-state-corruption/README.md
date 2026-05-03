# The 3 LangGraph State Bugs That Ship to Production Every Day

Standalone companion code for the video `langgraph-state-corruption`.

This project intentionally has its own `pyproject.toml`, `uv.lock`, and `.venv`. It follows the same pattern as the first video: separate modules per case, so you can record one bug or fix at a time.

## Quick Start

```bash
uv sync
PYTHONPATH=src uv run python -m langgraph_state_corruption.bug1_buggy
PYTHONPATH=src uv run python -m langgraph_state_corruption.bug1_fixed_shallow
PYTHONPATH=src uv run python -m langgraph_state_corruption.bug1_fixed_deep
PYTHONPATH=src uv run python -m langgraph_state_corruption.bug2_buggy
PYTHONPATH=src uv run python -m langgraph_state_corruption.bug2_fixed
PYTHONPATH=src uv run python -m langgraph_state_corruption.bug3_buggy
PYTHONPATH=src uv run python -m langgraph_state_corruption.bug3_fixed
```

## Cases

- Case 1: Dict field overwrite when `user_prefs` has no reducer
- Case 2: Duplicate side effect after a crash before checkpoint save
- Case 3: Parallel branches crash on `InvalidUpdateError` without a list reducer

## Fix Pattern

explicit reducers, idempotency tokens, and tests that pin both the failure and the fix

## Layout

```text
src/langgraph_state_corruption/
  bug1_buggy.py
  bug1_fixed_shallow.py
  bug1_fixed_deep.py
  bug2_buggy.py
  bug2_fixed.py
  bug3_buggy.py
  bug3_fixed.py
```
