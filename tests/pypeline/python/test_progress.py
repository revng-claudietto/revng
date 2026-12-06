#
# This file is distributed under the MIT License. See LICENSE.md for details.
#

import subprocess
import sys
import textwrap

import pytest

from revng.pypeline.utils.progress import Task


def test_default_task():
    with Task(2, "fallback") as task:
        assert task.step_index() == -1
        task.advance("first", single_subtask=True)
        assert task.step_name() == "first"
        task.advance("last")
        with pytest.raises(ValueError, match="remaining steps"):
            task.advance()
    assert task.completed()
    task.complete()
    with pytest.raises(RuntimeError, match="completed"):
        task.advance()
    with pytest.raises(RuntimeError, match="completed"), task:
        pass
    with pytest.raises(ValueError, match="nonnegative"):
        Task(-1)


def test_exception_completes_task():
    with pytest.raises(ValueError, match="example"), Task(None, "exception") as task:
        task.advance()
        raise ValueError("example")
    assert task.completed()


def test_optional_task_extension():
    # Keep test implementations out of other pipeboxes' registries.
    code = textwrap.dedent(
        """\
        from revng.pypeline.utils.progress import Task, task
        from revng.pypeline.utils.registry import register_all_subclasses
        register_all_subclasses(Task, singleton=True)
        events = []
        class CustomTask(Task):
            def advance(self, name="", single_subtask=False):
                super().advance(name, single_subtask)
                events.append(name)
        register_all_subclasses(Task, singleton=True)
        with task(1, "custom") as t:
            assert isinstance(t, CustomTask)
            t.advance("step")
        assert events == ["step"], events
        """
    )
    subprocess.run([sys.executable, "-c", code], check=True)
