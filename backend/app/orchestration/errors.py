"""A planned failure: a mission that cannot go on, with a message written for the operator."""


class MissionFailedError(Exception):
    """Raised by a node when the mission must end as `failed`; the message is shown as it is.

    Any other exception is a bug or an outage and is recorded with its type name.
    """
