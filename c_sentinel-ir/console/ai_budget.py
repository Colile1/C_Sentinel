"""
ai_budget.py - how often the public demo may use the paid-for AI service.

The answer text can come from Gemini or from a template built on the same
evidence. The free allowance is small and shared by every visitor, so each
visitor gets a few AI answers a day and the site as a whole gets a fixed number.
Past either limit the template answers instead; nobody sees an error.

A visitor can reset their own share by clearing the cookie. The site-wide limit
is the one that protects the allowance.

Author: Colile
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, timezone
from threading import Lock


def _today() -> date:
    """Purpose: the current UTC date. Inputs: none. Output: a date."""
    return datetime.now(timezone.utc).date()


class AiBudget:
    """
    Purpose: count AI answers per visitor and in total, starting again each day.
    Inputs:  per_visitor, per_day - the two limits. today - injectable clock.
    Output:  an object whose `take` says whether one more is allowed.
    """

    def __init__(
        self, *, per_visitor: int, per_day: int, today: Callable[[], date] = _today
    ) -> None:
        self._per_visitor = per_visitor
        self._per_day = per_day
        self._today = today
        self._day = today()
        self._used: Counter[str] = Counter()
        self._lock = Lock()

    def take(self, visitor: str) -> bool:
        """
        Purpose: use one AI answer if both limits allow it.
        Inputs:  visitor - who is asking.
        Output:  True when it was counted; False when the template must answer.
        """
        with self._lock:
            if self._today() != self._day:
                self._day = self._today()
                self._used.clear()
            if self._used[visitor] >= self._per_visitor or self._used.total() >= self._per_day:
                return False
            self._used[visitor] += 1
            return True
