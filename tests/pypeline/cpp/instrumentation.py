#!/usr/bin/env python3
#
# This file is distributed under the MIT License. See LICENSE.md for details.
#

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from revng.pypeline.utils.logger import get_logger

# This logger exists before the native extension is loaded.
logger = get_logger("python-test")


def child(library: str, mode: str, trace: str):
    from revng.internal.support import import_pipebox
    from revng.pypeline import initialize_pypeline
    from revng.pypeline.cli.pipeline.run_pipe import SimpleFileProvider
    from revng.pypeline.model import ReadOnlyModel
    from revng.pypeline.object import ObjectSet
    from revng.pypeline.runner_context import RunnerContext
    from revng.pypeline.utils.progress import task

    ext, _ = import_pipebox([str(Path(library).with_name("libmockPipeboxImpl.so")), library])
    initialize_pypeline()
    args = ["--debug-log=python-test", "--debug-log=pypeline-test"]
    if mode == "native":
        args += [f"--trace={trace}", "--progress-plain"]
    ext.initialize(set(), args)
    checks = TestCase()
    if mode == "configure":
        with checks.assertRaises(RuntimeError):
            ext.Task.configure(trace=str(Path(trace).parent / "missing" / "trace.json"))
        ext.Task.configure(
            trace=trace, progress=True, progress_plain=True, memory_profiler_interval=0
        )
    with checks.assertRaises(RuntimeError):
        ext.Task(-1)

    logger.debug_log("Python diagnostic")
    get_logger("quiet-test").debug_log("must not appear")
    get_logger("quiet-test").log("Visible error")
    # Handles with the same name share native state, even after collection.
    same = ext.Logger("python-test")
    assert same.debug
    del same
    assert ext.Logger("python-test").debug
    migration_logger = ext.Logger("pypeline-model-migration", True)
    assert migration_logger.debug

    # Zero-step tasks and progress bars also work with stderr redirected.
    with task(0, "empty"):
        pass

    model = ext.Model()
    Path(trace).with_suffix(".yml").write_bytes(bytes(model.serialize()))
    root = ext.ObjectID.root()
    with task(3, 'Python "quoted"\nλ') as outer:
        outer.advance("native pipe", single_subtask=True)
        RunnerContext().run_pipe(
            ext.CreateEntryPipe(""),
            SimpleFileProvider(Path(trace).parent),
            ReadOnlyModel(model),
            [ext.RootStringContainer()],
            [ObjectSet(root.kind())],
            [ObjectSet.from_list([root])],
            "",
        )
        outer.advance("exception")
        with checks.assertRaisesRegex(ValueError, "expected"), task(None, "exception scope"):
            raise ValueError("expected")
        outer.advance("thread")

        def worker():
            with checks.assertRaisesRegex(RuntimeError, "creating thread"):
                outer.complete()
            with task(0, "worker"):
                pass

        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(worker).result()
        with checks.assertRaisesRegex(RuntimeError, "remaining steps"):
            outer.advance()
        with task(None, "nested"), checks.assertRaisesRegex(RuntimeError, "nested"):
            outer.complete()
    assert outer.completed()
    outer.complete()
    with checks.assertRaisesRegex(RuntimeError, "completed"):
        outer.advance()

    args = ext.instrumentation_arguments("child.json")
    assert "--trace=child.json" in args
    assert "--debug-log=pypeline-test" in args
    assert "--debug-log=python-test" not in args
    assert "--debug-log=pypeline-model-migration" not in args
    ext.Task.close_trace()
    # Finalization is idempotent and subsequent tasks cannot corrupt the file.
    ext.Task.close_trace()
    with task(None, "after close"):
        pass
    print("payload")


def check_trace(path: Path, mixed: bool):
    events = json.loads(path.read_text())
    stacks: dict[tuple[int, int], list[str]] = {}
    names = set()
    for event in events:
        if event["ph"] not in ("B", "E"):
            continue
        key = event["pid"], event["tid"]
        stack = stacks.setdefault(key, [])
        name = event["name"]
        if event["ph"] == "B":
            if mixed and name == "Create entry":
                assert 'Python "quoted"\nλ' in stack
                assert "Pipe CreateEntryPipe" in stack
            names.add(name)
            stack.append(name)
        else:
            assert stack.pop() == name
    assert all(not stack for stack in stacks.values())
    assert "Create entry" in names
    if mixed:
        assert len(stacks) == 2
        assert {"worker", "exception scope"} <= names
        assert "after close" not in names


def main(library: str, runner: str):
    with TemporaryDirectory() as temporary_directory:
        directory = Path(temporary_directory)
        for mode in ("native", "configure"):
            trace = directory / f"{mode}.json"
            result = subprocess.run(
                [sys.executable, __file__, library, mode, str(trace)],
                capture_output=True,
                text=True,
            )
            assert result.returncode == 0, result.stderr
            assert result.stdout == "payload\n", result.stdout
            assert "Python diagnostic" in result.stderr
            assert "Native pipe diagnostic" in result.stderr
            assert "Visible error" in result.stderr
            assert "must not appear" not in result.stderr
            assert "nanobind: leaked" not in result.stderr
            assert result.stderr.count("Starting Create entry") == 1
            check_trace(trace, True)

        trace = directory / "standalone.json"
        result = subprocess.run(
            [
                runner,
                f"-load={Path(library).with_name('libmockPipeboxImpl.so')}",
                f"-load={library}",
                f"--trace={trace}",
                "--debug-log=pypeline-test",
                "--objects",
                "container",
                "/binary",
                "CreateEntryPipe",
                str(directory / "native.yml"),
                str(directory / "output.tar"),
            ],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
        assert "Native pipe diagnostic" in result.stderr
        check_trace(trace, False)


if __name__ == "__main__":
    if len(sys.argv) == 4:
        child(*sys.argv[1:])
    else:
        main(*sys.argv[1:])
