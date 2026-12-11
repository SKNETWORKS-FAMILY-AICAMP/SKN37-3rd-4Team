"""Record provider-reported tokens within one chat or evaluation request."""

from contextlib import contextmanager
from contextvars import ContextVar

_current_usage: ContextVar[list[int] | None] = ContextVar("openai_usage", default=None)


@contextmanager
def capture_usage():
    calls: list[int] = []
    token = _current_usage.set(calls)
    try:
        yield calls
    finally:
        _current_usage.reset(token)


def record_usage(response) -> None:
    calls = _current_usage.get()
    usage = getattr(response, "usage", None)
    total = getattr(usage, "total_tokens", None)
    if calls is not None and isinstance(total, int):
        calls.append(total)
