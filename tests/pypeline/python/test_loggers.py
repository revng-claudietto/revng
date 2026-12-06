#
# This file is distributed under the MIT License. See LICENSE.md for details.
#

import logging
import subprocess
import sys
import textwrap

from revng.pypeline.utils.logger import NamedLogHandler, get_logger, initialize_standard_logging


def test_optional_logger_extension():
    # A separate process keeps test subclasses out of the global registry used
    # by other pipeboxes and verifies replacing a registered default implementation.
    code = textwrap.dedent(
        """\
        from revng.pypeline.utils.logger import Logger, get_logger, initialize_loggers
        from revng.pypeline.utils.registry import register_all_subclasses
        register_all_subclasses(Logger, singleton=True)
        old_logger = get_logger("early")
        events = []
        class CustomLogger(Logger):
            def debug_log(self, message):
                events.append(message)
        register_all_subclasses(Logger, singleton=True)
        initialize_loggers()
        old_logger.debug_log("message")
        assert events == ["message"], events
    """
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_standard_logging(capsys):
    handler = NamedLogHandler()
    name = "python-test-handler"
    named_logger = get_logger(name)
    record = logging.LogRecord(name, logging.DEBUG, __file__, 1, "debug %s", ("message",), None)
    handler.handle(record)
    assert capsys.readouterr().err == ""
    named_logger.debug = True
    handler.handle(record)
    assert capsys.readouterr().err == f"[{name}] debug message\n"
    named_logger.debug = False
    record.levelno = logging.ERROR
    handler.handle(record)
    captured = capsys.readouterr()
    assert captured.err == "debug message\n"
    assert captured.out == ""


def test_logging_destinations(monkeypatch, capsys):
    root = logging.getLogger()
    stdout_handler = logging.StreamHandler(sys.stdout)
    monkeypatch.setattr(root, "handlers", [stdout_handler])
    initialize_standard_logging()
    assert root.handlers == [stdout_handler]
    root.warning("stdout message")
    captured = capsys.readouterr()
    assert captured.out == "stdout message\n"
    assert captured.err == ""
    root.handlers = [logging.StreamHandler(sys.stderr)]
    initialize_standard_logging()
    initialize_standard_logging()
    assert len(root.handlers) == 1
    assert isinstance(root.handlers[0], NamedLogHandler)


def test_hypercorn_logging(monkeypatch, capsys):
    from hypercorn.config import Config

    from revng.pypeline.cli.hypercorn import NamedHypercornLogger

    for name in ("hypercorn.error", "hypercorn.access"):
        std_logger = logging.getLogger(name)
        for attribute in ("handlers", "level", "propagate"):
            monkeypatch.setattr(std_logger, attribute, getattr(std_logger, attribute))
    logger = get_logger("hypercorn.error")
    monkeypatch.setattr(logger, "debug", True)
    config = Config()
    config.accesslog = "-"
    bridge = NamedHypercornLogger(config)
    bridge.error_logger.debug("server debug message")
    bridge.access_logger.info("access output")
    captured = capsys.readouterr()
    assert captured.err == "[hypercorn.error] server debug message\n"
    assert "access output" in captured.out
