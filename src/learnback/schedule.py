"""Spaced-review schedule, worked out from past attempts. Pure: no clock, no database."""
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import NamedTuple

from .progress import Result

INTERVALS = (timedelta(days=2), timedelta(days=7), timedelta(days=30))
RETIRED = len(INTERVALS)


class Schedule(NamedTuple):
    stage: int  # index into INTERVALS, or RETIRED
    due: datetime | None  # None once retired

    def is_due(self, now: datetime) -> bool:
        return self.due is not None and self.due <= now


def _at(stage: int, when: datetime) -> Schedule:
    return Schedule(stage, when + INTERVALS[stage]) if stage < RETIRED else Schedule(RETIRED, None)


def replay(history: Iterable[tuple[datetime, Result]]) -> Schedule | None:
    """Replay attempts, oldest first. None if there are none: the question is not scheduled yet."""
    state: Schedule | None = None
    for when, result in history:
        if state is None or result == "missed":
            state = _at(0, when)
        elif state.is_due(when):
            state = _at(state.stage + (result == "correct"), when)
        # else: answered early, or already retired, so nothing changes
    return state
