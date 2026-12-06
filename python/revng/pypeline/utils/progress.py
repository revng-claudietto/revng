#
# This file is distributed under the MIT License. See LICENSE.md for details.
#

from __future__ import annotations

from .registry import get_singleton


class Task:
    """Optional pipebox implementation of LLVM's progress Task.

    Use ``with task(count, name) as progress`` and call ``advance`` before
    each step. Scopes must be nested and stay on their creating thread; do
    not keep one open across an await or a generator yield. The default
    implementation tracks progress without producing output.
    """

    def __init__(self, total_steps: int | None, name: str = ""):
        if total_steps is not None and total_steps < 0:
            raise ValueError("total_steps must be nonnegative")
        self._total_steps = total_steps
        self._name = name
        self._step_name = ""
        self._step_index = -1
        self._completed = False

    def name(self) -> str:
        return self._name

    def step_name(self) -> str:
        return self._step_name

    def step_index(self) -> int:
        return self._step_index

    def total_steps(self) -> int | None:
        return self._total_steps

    def completed(self) -> bool:
        return self._completed

    def advance(self, name: str = "", single_subtask: bool = False) -> None:
        if self._completed:
            raise RuntimeError("Cannot advance a completed task")
        if self._total_steps is not None and self._step_index + 1 >= self._total_steps:
            raise ValueError("Task has no remaining steps")
        self._step_index += 1
        self._step_name = name

    def complete(self) -> None:
        self._completed = True

    def __enter__(self) -> Task:
        if self.completed():
            raise RuntimeError("Cannot re-enter a completed task")
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.complete()

    @staticmethod
    def configure(
        trace: str = "",
        progress: bool = False,
        progress_plain: bool = False,
        high_resolution_memory_tracing: bool = False,
        memory_profiler_interval: int | None = None,
    ) -> None:
        """Configure output, if the pipebox implements progress reporting."""
        if trace or progress or progress_plain or high_resolution_memory_tracing:
            raise ValueError("This pipebox does not implement progress reporting")
        if memory_profiler_interval is not None:
            raise ValueError("This pipebox does not implement memory tracing")

    @staticmethod
    def close_trace() -> None:
        """Flush and finish trace output at CLI exit, including error exits."""


def task(total_steps: int | None, name: str = "") -> Task:
    """Create a task using the optional implementation supplied by the pipebox."""
    try:
        implementation = get_singleton(Task)
    except TypeError:
        implementation = Task
    return implementation(total_steps, name)
