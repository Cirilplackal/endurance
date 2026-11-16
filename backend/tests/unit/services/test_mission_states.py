"""Tests for the mission lifecycle table: every pair of statuses is checked."""

import itertools

import pytest

from app.schemas.mission import MissionStatus
from app.schemas.mission import MissionStatus as S
from app.services.mission_states import (
    ACTIVE_STATUSES,
    ALLOWED_TRANSITIONS,
    TERMINAL_STATUSES,
    InvalidTransitionError,
    can_transition,
    is_terminal,
    transition,
)

# The lifecycle from docs/contracts.md, section 3, written out independently of the code.
ALLOWED: set[tuple[MissionStatus, MissionStatus]] = {
    (S.DRAFT, S.PLANNING),
    (S.PLANNING, S.AWAITING_APPROVAL),
    (S.AWAITING_APPROVAL, S.EXECUTING),
    (S.EXECUTING, S.COMPLETED),
    (S.AWAITING_APPROVAL, S.REJECTED),
    (S.DRAFT, S.FAILED),
    (S.PLANNING, S.FAILED),
    (S.AWAITING_APPROVAL, S.FAILED),
    (S.EXECUTING, S.FAILED),
}
ALL_PAIRS: list[tuple[MissionStatus, MissionStatus]] = list(
    itertools.product(MissionStatus, MissionStatus)
)


def _name(pair: tuple[MissionStatus, MissionStatus]) -> str:
    return f"{pair[0].value}->{pair[1].value}"


# Sorted up front so mypy checks the key function against the pair type.
ALLOWED_SORTED = sorted(ALLOWED, key=_name)
REJECTED_SORTED = sorted(set(ALL_PAIRS) - ALLOWED, key=_name)


@pytest.mark.parametrize("pair", ALLOWED_SORTED, ids=_name)
def test_every_allowed_transition_succeeds(pair: tuple[MissionStatus, MissionStatus]) -> None:
    current, target = pair

    assert can_transition(current, target)
    assert transition(current, target) is target


@pytest.mark.parametrize("pair", REJECTED_SORTED, ids=_name)
def test_every_other_pair_is_rejected(pair: tuple[MissionStatus, MissionStatus]) -> None:
    current, target = pair

    assert not can_transition(current, target)
    with pytest.raises(InvalidTransitionError):
        transition(current, target)


def test_the_table_covers_every_pair_exactly_once() -> None:
    assert len(ALL_PAIRS) == 49
    assert len(ALLOWED) == 9
    assert {(c, t) for c, targets in ALLOWED_TRANSITIONS.items() for t in targets} == ALLOWED


@pytest.mark.parametrize("terminal", [S.COMPLETED, S.REJECTED, S.FAILED])
def test_terminal_statuses_cannot_be_left(terminal: MissionStatus) -> None:
    assert is_terminal(terminal)
    for target in MissionStatus:
        assert not can_transition(terminal, target)
        with pytest.raises(InvalidTransitionError):
            transition(terminal, target)


@pytest.mark.parametrize("active", [S.DRAFT, S.PLANNING, S.AWAITING_APPROVAL, S.EXECUTING])
def test_active_statuses_are_not_terminal_and_can_fail(active: MissionStatus) -> None:
    assert not is_terminal(active)
    assert can_transition(active, S.FAILED)


def test_active_and_terminal_statuses_partition_all_statuses() -> None:
    assert ACTIVE_STATUSES | TERMINAL_STATUSES == set(MissionStatus)
    assert not ACTIVE_STATUSES & TERMINAL_STATUSES


@pytest.mark.parametrize("status", list(MissionStatus))
def test_a_status_cannot_move_to_itself(status: MissionStatus) -> None:
    assert not can_transition(status, status)


def test_only_a_mission_awaiting_approval_can_be_rejected() -> None:
    sources = {current for current in MissionStatus if can_transition(current, S.REJECTED)}

    assert sources == {S.AWAITING_APPROVAL}


def test_a_mission_cannot_skip_the_approval_step() -> None:
    assert not can_transition(S.PLANNING, S.EXECUTING)
    assert not can_transition(S.DRAFT, S.EXECUTING)


def test_the_error_names_both_statuses_and_maps_to_http_409() -> None:
    with pytest.raises(InvalidTransitionError) as info:
        transition(S.DRAFT, S.COMPLETED)

    error = info.value
    assert (error.current, error.target) == (S.DRAFT, S.COMPLETED)
    assert error.status_code == 409
    assert error.code == "invalid_transition"
    assert "draft" in error.message
    assert "completed" in error.message


def test_the_error_for_a_terminal_mission_says_it_is_final() -> None:
    with pytest.raises(InvalidTransitionError) as info:
        transition(S.REJECTED, S.EXECUTING)

    assert "rejected mission cannot change status" in info.value.message
