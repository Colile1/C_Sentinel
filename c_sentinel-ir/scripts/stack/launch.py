"""
launch.py - bring the stack up, wait for it, and fill it with demo data.

Every step can be repeated: seeding skips what exists, and loading the graph
creates only what is not there yet.

Author: Colile
"""

from __future__ import annotations

import time

from stack.shell import PROJECT_ROOT, VENV_PYTHON, compose, fail, run

_ATTACK_CAPTURE = PROJECT_ROOT / "docs" / "evidence" / "step15-attack-events.jsonl"
_READY_WITHIN_SECONDS = 240
_POLL_SECONDS = 5


def _python(*arguments: str, quiet: bool = False) -> int:
    """Purpose: run one of the project's scripts. Inputs: its arguments.
    Output: its exit code."""
    return run([str(VENV_PYTHON), *arguments], quiet=quiet)


def start_containers(fresh: bool) -> None:
    """Purpose: build and start every container. Inputs: fresh - rebuild the
    images without the cache. Output: None; stops when Docker reports a failure."""
    if fresh and compose("build", "--no-cache") != 0:
        fail("the images did not build.")
    if compose("up", "--build", "-d") != 0:
        fail("docker compose up failed.")
    # `up` does not notice an edited configuration file; this re-reads it.
    compose("kill", "-s", "SIGHUP", "prometheus", quiet=True)


def wait_until_ready() -> None:
    """
    Purpose: wait for every check in verify_stack.py to pass. Kong and Neo4j
             need a minute or more after their containers start.
    Inputs:  none.
    Output:  None; stops with the failing checks when time runs out.
    """
    print("Waiting for the stack to be ready")
    deadline = time.monotonic() + _READY_WITHIN_SECONDS
    while _python("scripts/verify_stack.py", quiet=True) != 0:
        if time.monotonic() > deadline:
            _python("scripts/verify_stack.py")
            fail(f"the stack was not ready within {_READY_WITHIN_SECONDS} seconds.")
        time.sleep(_POLL_SECONDS)
    _python("scripts/verify_stack.py")


def load_graph() -> bool:
    """
    Purpose: put the committed attack capture into the knowledge graph, so there
             is something to ask about before anything has happened. soc-service
             adds live alerts to the same graph, so it is never cleared here.
    Inputs:  none.
    Output:  True when the graph loaded.
    """
    return _python("-m", "kg.loader.main", "--file", str(_ATTACK_CAPTURE)) == 0


def start(*, fresh: bool, workflow: bool) -> bool:
    """
    Purpose: the whole start sequence.
    Inputs:  fresh - rebuild the images. workflow - run the demo workflow after.
    Output:  True when every step worked. A data problem is reported and does
             not stop the stack.
    """
    start_containers(fresh)
    wait_until_ready()
    steps = {
        "Seeding demo users and assets": lambda: _python("scripts/seed_data.py") == 0,
        "Loading the knowledge graph": load_graph,
    }
    if workflow:
        steps["Running the business workflow"] = lambda: _python("client/demo_workflow.py") == 0
    failed = []
    for title, step in steps.items():
        print(f"\n{title}")
        if not step():
            failed.append(title)
    for title in failed:
        print(f"Problem: {title} did not finish. Check the values in deploy/.env.")
    return not failed
