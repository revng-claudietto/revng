#!/usr/bin/env python3
#
# This file is distributed under the MIT License. See LICENSE.md for details.
#

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from revng.pypeline.utils.logger import get_logger

# Create a logger before loading the native implementation.
logger = get_logger("python-test")


def child(library: str, model_path: str):
    from revng.internal.support import import_pipebox
    from revng.pypeline import initialize_pypeline
    from revng.pypeline.cli.pipeline.run_pipe import SimpleFileProvider
    from revng.pypeline.model import ReadOnlyModel
    from revng.pypeline.object import ObjectSet
    from revng.pypeline.runner_context import RunnerContext

    ext, _ = import_pipebox([str(Path(library).with_name("libmockPipeboxImpl.so")), library])
    initialize_pypeline()
    ext.initialize(set(), ["--debug-log=python-test", "--debug-log=pypeline-test"])

    logger.debug_log("Python diagnostic")
    get_logger("quiet-test").debug_log("must not appear")
    get_logger("quiet-test").log("Visible error")
    same = ext.Logger("python-test")
    assert same.debug
    del same
    assert ext.Logger("python-test").debug
    assert ext.Logger("pypeline-model-migration", True).debug

    model = ext.Model()
    Path(model_path).write_bytes(bytes(model.serialize()))
    root = ext.ObjectID.root()
    RunnerContext().run_pipe(
        ext.CreateEntryPipe(""),
        SimpleFileProvider(Path(model_path).parent),
        ReadOnlyModel(model),
        [ext.RootStringContainer()],
        [ObjectSet(root.kind())],
        [ObjectSet.from_list([root])],
        "",
    )
    args = ext.instrumentation_arguments()
    assert "--debug-log=pypeline-test" in args
    assert "--debug-log=python-test" not in args
    assert "--debug-log=pypeline-model-migration" not in args
    print("payload")


def main(library: str, runner: str):
    with TemporaryDirectory() as temporary_directory:
        directory = Path(temporary_directory)
        model = directory / "model.yml"
        result = subprocess.run(
            [sys.executable, __file__, library, "child", str(model)],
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

        result = subprocess.run(
            [
                runner,
                f"-load={Path(library).with_name('libmockPipeboxImpl.so')}",
                f"-load={library}",
                "--debug-log=pypeline-test",
                "--objects",
                "container",
                "/binary",
                "CreateEntryPipe",
                str(model),
                str(directory / "output.tar"),
            ],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
        assert "Native pipe diagnostic" in result.stderr


if __name__ == "__main__":
    if len(sys.argv) == 4:
        child(sys.argv[1], sys.argv[3])
    else:
        main(*sys.argv[1:])
