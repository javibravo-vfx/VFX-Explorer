"""Opt-in startup diagnostics: leave the layout and page order unchanged."""
import sys
import time

_ENABLED = "--startup-timing" in sys.argv
_STACK_TIMINGS = []


def add_page(stack, page, label):
    if not _ENABLED:
        return stack.addWidget(page)
    started = time.perf_counter()
    try:
        return stack.addWidget(page)
    finally:
        _STACK_TIMINGS.append((label, (time.perf_counter() - started) * 1000))


def stack_report():
    return "Stack addWidget calls (milliseconds; measured in order)\n" + "\n".join(
        f"{label:54s} {ms:8.2f}" for label, ms in _STACK_TIMINGS) + "\n"
