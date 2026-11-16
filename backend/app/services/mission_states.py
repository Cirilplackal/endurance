"""Mission lifecycle: which status changes are allowed. Pure; no database, network or clock.

draft -> planning -> awaiting_approval -> executing -> completed, with awaiting_approval ->
rejected, and any active state -> failed. Completed, rejected and failed are final.
"""

from app.core.errors import AppError
from app.schemas.mission import MissionStatus

# Statuses a mission can still leave.
ACTIVE_STATUSES = frozenset(
    {
        MissionStatus.DRAFT,
        MissionStatus.PLANNING,
        MissionStatus.AWAITING_APPROVAL,
        MissionStatus.EXECUTING,
    }
)
# Statuses a mission can never leave.
TERMINAL_STATUSES = frozenset(
    {MissionStatus.COMPLETED, MissionStatus.REJECTED, MissionStatus.FAILED}
)

# The one place the lifecycle is written down: each status and the statuses it may move to.
ALLOWED_TRANSITIONS: dict[MissionStatus, frozenset[MissionStatus]] = {
    MissionStatus.DRAFT: frozenset({MissionStatus.PLANNING, MissionStatus.FAILED}),
    MissionStatus.PLANNING: frozenset({MissionStatus.AWAITING_APPROVAL, MissionStatus.FAILED}),
    MissionStatus.AWAITING_APPROVAL: frozenset(
        {MissionStatus.EXECUTING, MissionStatus.REJECTED, MissionStatus.FAILED}
    ),
    MissionStatus.EXECUTING: frozenset({MissionStatus.COMPLETED, MissionStatus.FAILED}),
    MissionStatus.COMPLETED: frozenset(),
    MissionStatus.REJECTED: frozenset(),
    MissionStatus.FAILED: frozenset(),
}


class InvalidTransitionError(AppError):
    """A mission was asked to make a move the lifecycle does not allow (HTTP 409)."""

    def __init__(self, current: MissionStatus, target: MissionStatus) -> None:
        if current in TERMINAL_STATUSES:
            message = f"A {current.value} mission cannot change status (asked for {target.value})."
        else:
            message = f"A mission cannot move from {current.value} to {target.value}."
        super().__init__("invalid_transition", message, status_code=409)
        self.current = current
        self.target = target


def can_transition(current: MissionStatus, target: MissionStatus) -> bool:
    """Return whether a mission in `current` may move to `target`."""
    return target in ALLOWED_TRANSITIONS[current]


def is_terminal(status: MissionStatus) -> bool:
    """Return whether no move can leave `status`."""
    return status in TERMINAL_STATUSES


def transition(current: MissionStatus, target: MissionStatus) -> MissionStatus:
    """Return `target` if the move is allowed, otherwise raise `InvalidTransitionError`."""
    if not can_transition(current, target):
        raise InvalidTransitionError(current, target)
    return target
