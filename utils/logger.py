"""
Logging configuration module.
Single root logger with console + file handler. All child loggers propagate.
"""

import logging
import logging.handlers
from config import Config

_configured = False


def setup_logger(name: str = "TradingBot") -> logging.Logger:
    """
    Configure root logger once, return named child logger.
    All child loggers propagate to root — no duplicate output, single log file.
    """
    global _configured
    root = logging.getLogger()

    if not _configured:
        _configured = True
        level = getattr(logging, Config.LOG_LEVEL.upper(), logging.INFO)
        root.setLevel(level)

        fmt = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )

        # Console handler (UTF-8 safe on Windows)
        ch = logging.StreamHandler()
        ch.setLevel(level)
        if hasattr(ch.stream, 'reconfigure'):
            ch.stream.reconfigure(encoding='utf-8', errors='replace')
        ch.setFormatter(fmt)
        root.addHandler(ch)

        # Rotating file handler — single log file
        fh = logging.handlers.RotatingFileHandler(
            Config.LOG_FILE, maxBytes=10_485_760, backupCount=5, encoding='utf-8'
        )
        fh.setLevel(level)
        fh.setFormatter(fmt)
        root.addHandler(fh)

    # Return named child logger (no own handlers — propagates to root)
    child = logging.getLogger(name)
    return child
