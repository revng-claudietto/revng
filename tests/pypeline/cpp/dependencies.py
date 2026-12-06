#!/usr/bin/env python3
#
# This file is distributed under the MIT License. See LICENSE.md for details.
#

import subprocess
import sys
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import yaml

from revng.internal.cli._commands.pypeline_commands import _generate_native_arguments
from revng.internal.support import import_pipebox
from revng.pypeline import initialize_pypeline
from revng.pypeline.model import ReadOnlyModel
from revng.pypeline.object import ObjectSet
from revng.pypeline.runner_context import RunnerContext


def main():
    library, runner, mode = sys.argv[1:]
    implementation = str(Path(library).with_name("libmockPipeboxImpl.so"))
    ext, _ = import_pipebox([implementation, library])
    ext.initialize(set(), [f"--dependency-keys={mode}"])
    initialize_pypeline()
    assert ext.Model.invalidation_keys_are_text() is (mode == "path")
    model = ext.Model()
    context = SimpleNamespace(
        obj=SimpleNamespace(
            pipebox=SimpleNamespace(
                _module=ext, _native_libraries=[Path(implementation), Path(library)]
            )
        )
    )
    native_arguments = _generate_native_arguments(context)
    paths = ["/Architecture", "/DefaultABI"]
    expected = ext.Model.encode_dependency_paths(paths)
    assert len(expected) == 1
    assert expected[0][1].bit_count() == 2
    assert ext.Model.encode_dependency_paths(["/Functions/:Invalid"])[0][1] == 1
    root = ext.ObjectID.root()
    pipe = ext.CreateEntryPipe("")
    result = pipe.run(
        object(),
        ReadOnlyModel(model),
        [ext.RootStringContainer()],
        [ObjectSet(root.kind())],
        [ObjectSet.from_list([root])],
        "",
    )
    assert result.dependencies == [[(root, expected[0])]]

    # Both sides of a collection insertion/removal use the same encoder,
    # including the element membership path.
    raw = yaml.safe_load(bytes(model.serialize()))
    raw["ImportedLibraries"] = ["a.so"]
    changed = ext.Model.deserialize(yaml.safe_dump(raw).encode())[0]
    for diff in [model.diff(changed), changed.diff(model)]:
        assert diff.changed_dependencies() == ext.Model.encode_dependency_paths(diff.paths())
        assert any("a.so" in path for path in diff.paths())

    # Check independent processes and the standalone C++ YAML writer against
    # the in-process caster and collector, including binary keys.
    with TemporaryDirectory() as directory:
        directory = Path(directory)
        model_path = directory / "model.yml"
        model_path.write_bytes(bytes(model.serialize()))
        (directory / "outputs").mkdir()
        for attempt in range(2):
            dependencies = directory / "dependencies.tar"
            subprocess.run(
                [
                    runner,
                    *native_arguments,
                    "--dependencies",
                    str(dependencies),
                    "--objects",
                    "container",
                    "/binary",
                    "CreateEntryPipe",
                    str(model_path),
                    str(directory / "outputs/container.tar"),
                ],
                check=True,
            )
            with tarfile.open(dependencies) as tar:
                rows = yaml.safe_load(tar.extractfile("dependencies.yml"))
            assert rows == [[0, root.serialize(), *expected[0]]]
            loaded = RunnerContext()._pipe_load_results(
                directory, pipe, [ext.RootStringContainer()]
            )
            assert loaded.dependencies == result.dependencies


if __name__ == "__main__":
    main()
