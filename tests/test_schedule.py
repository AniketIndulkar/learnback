from datetime import datetime, timedelta, timezone

import pytest

from learnback.schedule import Schedule, replay

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def day(n: float) -> datetime:
    return T0 + timedelta(days=n)


def test_no_attempts_is_not_scheduled():
    assert replay([]) is None


@pytest.mark.parametrize("result", ["correct", "partial", "missed"])
def test_first_attempt_enters_at_two_days_whatever_the_result(result):
    assert replay([(T0, result)]) == Schedule(stage=0, due=day(2))


@pytest.mark.parametrize("history, expected", [
    # due attempts: the next date counts from the attempt, not from the old due date
    ([(5, "correct")], Schedule(1, day(12))),
    ([(5, "partial")], Schedule(0, day(7))),
    ([(5, "missed")], Schedule(0, day(7))),
    ([(2, "correct"), (9, "correct")], Schedule(2, day(39))),
    ([(2, "correct"), (9, "partial")], Schedule(1, day(16))),
    ([(2, "correct"), (9, "missed")], Schedule(0, day(11))),
    ([(2, "correct"), (9, "correct"), (39, "partial")], Schedule(2, day(69))),
    # early attempts change nothing, except a miss
    ([(1, "correct")], Schedule(0, day(2))),
    ([(1, "partial")], Schedule(0, day(2))),
    ([(1, "missed")], Schedule(0, day(3))),
    ([(2, "correct"), (4, "correct")], Schedule(1, day(9))),
    ([(2, "correct"), (4, "missed")], Schedule(0, day(6))),
    # retirement, and coming back
    ([(2, "correct"), (9, "correct"), (39, "correct")], Schedule(3, None)),
    ([(2, "correct"), (9, "correct"), (39, "correct"), (50, "correct"), (51, "partial")], Schedule(3, None)),
    ([(2, "correct"), (9, "correct"), (39, "correct"), (100, "missed")], Schedule(0, day(102))),
    ([(2, "correct"), (9, "correct"), (39, "correct"), (100, "missed"), (102, "correct")], Schedule(1, day(109))),
])
def test_replay_after_first_attempt(history, expected):
    assert replay([(T0, "correct")] + [(day(n), r) for n, r in history]) == expected


@pytest.mark.parametrize("offset, stage", [(-1, 0), (0, 1), (1, 1)])
def test_attempt_around_the_due_second(offset, stage):
    assert replay([(T0, "correct"), (day(2) + timedelta(seconds=offset), "correct")]).stage == stage


@pytest.mark.parametrize("offset, due", [(-1, False), (0, True), (1, True)])
def test_is_due_boundary(offset, due):
    assert replay([(T0, "correct")]).is_due(day(2) + timedelta(seconds=offset)) is due


def test_retired_is_never_due():
    assert Schedule(3, None).is_due(day(9999)) is False
