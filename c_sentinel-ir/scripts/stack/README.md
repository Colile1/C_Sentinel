# scripts/stack/

The steps behind `scripts/manage.py`. Standard library only, because `setup` runs before anything is
installed.

| File | Responsibility |
|------|----------------|
| `shell.py` | Paths, running other programs, finding Docker, printing this install's logins |
| `install.py` | Create `.venv`, install the pinned packages, write `deploy/.env` with random secrets |
| `launch.py` | Start the containers, wait until every check passes, seed the data, load the graph |
