#
# This file is distributed under the MIT License. See LICENSE.md for details.
#

import logging
import sys

from .registry import get_singleton

_loggers: dict[str, "Logger"] = {}


class Logger:
    """Named stderr logger, optionally implemented by the pipebox.

    ``debug_log`` is controlled by --debug-log; ``log`` always emits diagnostics.
    Instances obtained before loading the pipebox bind to its implementation
    lazily, so module-level loggers also participate in native logging.
    """

    def __init__(self, module_name: str, debug: bool = False) -> None:
        self.module_name = module_name
        self._debug = debug
        self._implementation: Logger | None = None

    def _backend(self) -> "Logger | None":
        if type(self) is not Logger:
            return None
        if self._implementation is None:
            try:
                implementation = get_singleton(Logger)
            except TypeError:
                return None
            if implementation is not Logger:
                self._implementation = implementation(self.module_name, self._debug)
        return self._implementation

    @property
    def debug(self) -> bool:
        backend = self._backend()
        return backend.debug if backend is not None else self._debug

    @debug.setter
    def debug(self, enabled: bool) -> None:
        self._debug = enabled
        backend = self._backend()
        if backend is not None:
            backend.debug = enabled

    def log(self, message: str) -> None:
        backend = self._backend()
        if backend is not None:
            backend.log(message)
        else:
            sys.stderr.write(message + "\n")

    def debug_log(self, message: str) -> None:
        backend = self._backend()
        if backend is not None:
            backend.debug_log(message)
        elif self._debug:
            sys.stderr.write(f"[{self.module_name}] {message}\n")


def get_logger(module_name: str, debug: bool = False) -> Logger:
    """Get a logger for a given module name."""
    if module_name not in _loggers:
        _loggers[module_name] = Logger(module_name, debug)
    elif debug:
        _loggers[module_name].debug = True
    return _loggers[module_name]


def initialize_loggers() -> None:
    # Register Python names with the native logger before LLVM parses --debug-log.
    for logger in _loggers.values():
        logger._backend()


def enable_debug_logs(names: tuple[str, ...]) -> None:
    for name in names:
        get_logger(name).debug = True
        logging.getLogger(name).setLevel(logging.DEBUG)


def debug_log_arguments() -> list[str]:
    """Preserve enabled Python loggers in subprocesses and reproducers."""
    return [f"--debug-log={name}" for name, logger in _loggers.items() if logger.debug]


class NamedLogHandler(logging.Handler):
    """Route standard-library logging through the same named loggers."""

    def emit(self, record: logging.LogRecord) -> None:
        logger = get_logger(record.name)
        if record.levelno >= logging.WARNING:
            logger.log(self.format(record))
        elif logger.debug:
            logger.debug_log(self.format(record))


def initialize_standard_logging() -> None:
    root = logging.getLogger()
    # Keep explicit file/stdout handlers. Replace only the usual stderr sink.
    replace_stderr = False
    for handler in root.handlers[:]:
        if isinstance(handler, logging.StreamHandler) and handler.stream in (
            sys.stderr,
            sys.__stderr__,
        ):
            root.removeHandler(handler)
            replace_stderr = True
    if (replace_stderr or not root.handlers) and not any(
        isinstance(handler, NamedLogHandler) for handler in root.handlers
    ):
        root.addHandler(NamedLogHandler())


pypeline_logger = get_logger("pypeline")
"""
The pre-initialized logger to use inside pypeline code.
"""
