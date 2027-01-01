# scripts/tests/

Tests for the set-up steps in `scripts/stack/`. They need no containers.

| File | Covers |
|------|--------|
| `test_install.py` | Adding missing secrets to `deploy/.env` without changing a value already there |

Run them with `python scripts/run_tests.py common`.
