from __future__ import annotations


class AppError(Exception):
    """An error with a stable code. The screens translate the code into a plain EN/ES message."""

    def __init__(self, code: str, status_code: int = 400, detail: str | None = None):
        super().__init__(code)
        self.code = code
        self.status_code = status_code
        self.detail = detail
