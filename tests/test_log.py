import logging

from claude_turbo.__main__ import configure_logging


def test_configure_logging_writes_the_job_line(tmp_path) -> None:
    path = tmp_path / "logs" / "claude-turbo.log"
    logger = logging.getLogger("claude_turbo")
    previous_propagate = logger.propagate
    previous_level = logger.level
    previous_handlers = list(logger.handlers)
    try:
        configure_logging(str(path))
        logging.getLogger("claude_turbo.worker").info(
            "job_abc status=succeeded duration=1.0s"
        )
        for handler in logger.handlers:
            handler.flush()
        assert "job_abc status=succeeded duration=1.0s" in path.read_text(encoding="utf-8")
    finally:
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        for handler in previous_handlers:
            logger.addHandler(handler)
        logger.propagate = previous_propagate
        logger.setLevel(previous_level)
