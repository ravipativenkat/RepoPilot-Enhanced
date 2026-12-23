"""Operating-mode rules (manual / semi-automatic / automatic)."""


class ConfirmationRequired(Exception):
    """Raised when the current operating mode needs an explicit confirmation flag."""


def require_confirmation(mode: str, confirm: bool, *, always: bool = False, action: str = "This action") -> None:
    """Security blocks and irreversible actions always need ``confirm=True``.

    In MANUAL mode every state-changing action needs it; SEMI-AUTOMATIC and
    AUTOMATIC rely on the user clicking the action and the preview/apply flow.
    """
    if (always or mode == "manual") and not confirm:
        raise ConfirmationRequired(f"{action} requires explicit confirmation in {mode} mode.")
