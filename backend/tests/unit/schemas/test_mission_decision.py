"""Tests for the body of POST /missions/{id}/decision."""

import pytest
from pydantic import ValidationError

from app.schemas.mission import MissionDecision


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_the_two_decisions_are_accepted(decision: str) -> None:
    assert MissionDecision.model_validate({"decision": decision}).decision == decision


@pytest.mark.parametrize("decision", ["maybe", "", "APPROVE", None])
def test_any_other_decision_is_refused(decision: object) -> None:
    with pytest.raises(ValidationError):
        MissionDecision.model_validate({"decision": decision})


def test_a_missing_decision_is_refused() -> None:
    with pytest.raises(ValidationError):
        MissionDecision.model_validate({})


def test_the_note_is_optional() -> None:
    assert MissionDecision(decision="approve").note is None


def test_the_note_is_trimmed() -> None:
    assert MissionDecision(decision="reject", note="  Wrong region.  ").note == "Wrong region."


@pytest.mark.parametrize("note", ["", "   ", "\n"])
def test_a_blank_note_means_no_note(note: str) -> None:
    assert MissionDecision(decision="reject", note=note).note is None


def test_a_note_over_2000_characters_is_refused() -> None:
    with pytest.raises(ValidationError):
        MissionDecision(decision="reject", note="x" * 2001)
