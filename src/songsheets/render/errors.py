"""The errors `render` raises (a program is missing, ran too long, or failed) and its warning."""

from __future__ import annotations

from collections.abc import Sequence

__all__ = [
    "ProgramMissingError",
    "RenderError",
    "RenderFailedError",
    "RenderTimeoutError",
    "WordLeftRunningWarning",
]


class RenderError(Exception):
    """Something went wrong running LibreOffice, Ghostscript or Word."""


class ProgramMissingError(RenderError):
    """A program `render` needs is not installed where it looked."""

    def __init__(self, program: str, looked_in: Sequence[str], hint: str) -> None:
        self.program = program
        self.looked_in = tuple(looked_in)
        self.hint = hint
        places = "; ".join(self.looked_in) if self.looked_in else "nowhere"
        super().__init__(f"{program} was not found. Looked in: {places}. {hint}")


class RenderTimeoutError(RenderError):
    """A program ran past its time limit and was stopped, with every process it started.

    ``left_running`` lists processes that may belong to the run but could not be told
    apart from others, so were not stopped (Word's fallback, Task 6); the message names
    them so the user can check them.
    """

    def __init__(self, program: str, seconds: float, *, left_running: Sequence[int] = ()) -> None:
        self.program = program
        self.seconds = seconds
        self.left_running = tuple(left_running)
        if self.left_running:
            ids = ", ".join(str(pid) for pid in self.left_running)
            ending = (
                "; it may have left one of these processes running, which could not be told "
                f"apart from others and were not stopped: {ids}. Check them in Task Manager."
            )
        else:
            ending = ", with every process it started."
        super().__init__(
            f"{program} did not finish within {seconds:g} seconds and was stopped{ending}"
        )


class RenderFailedError(RenderError):
    """A program could not start, exited with an error, or did not write what it should."""

    def __init__(self, program: str, exit_code: int | None, detail: str) -> None:
        self.program = program
        self.exit_code = exit_code
        self.detail = detail
        how = "no exit code" if exit_code is None else f"exit code {exit_code}"
        super().__init__(f"{program} failed ({how}): {detail}")


class WordLeftRunningWarning(UserWarning):
    """An export with Word succeeded, but a Word it started may still be running.

    Issued with `warnings.warn`, since the PDF is good and an error would hide it; a caller
    that wants it to fail can turn it into an error with a warnings filter.
    ``left_running`` holds the process ids (empty when the id is not known) and ``reason``
    says why it was not stopped.
    """

    def __init__(self, left_running: Sequence[int], reason: str) -> None:
        self.left_running = tuple(left_running)
        self.reason = reason
        ids = ", ".join(str(pid) for pid in self.left_running) or "id not known"
        super().__init__(
            f"Microsoft Word may still be running (process {ids}): {reason}. "
            "Check it in Task Manager."
        )
