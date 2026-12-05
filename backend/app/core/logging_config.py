import logging
import re
import sys

_SENSITIVE_PATTERN = re.compile(
    r"(password|token|secret|authorization|bearer\s+[A-Za-z0-9._-]+|/downloads/[A-Za-z0-9_\-.=]+)",
    re.IGNORECASE,
)


def _redact_text(value: str) -> str:
    return _SENSITIVE_PATTERN.sub("[REDACTED]", value)


class RedactingFilter(logging.Filter):
    """Ensure accidental token strings or signed download URLs never reach log output."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _redact_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    _redact_text(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: _redact_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def configure_logging(debug: bool = False) -> None:
    level = logging.DEBUG if debug else logging.INFO
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(RedactingFilter())
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level)
    root.addHandler(handler)

    # Keep uvicorn access logger wrapped with the same redacting filter
    access_logger = logging.getLogger("uvicorn.access")
    access_logger.setLevel(logging.WARNING if not debug else logging.INFO)
    access_logger.addFilter(RedactingFilter())
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
