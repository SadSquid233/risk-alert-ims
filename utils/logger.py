"""统一运行日志：写入 data/app.log 文本文件，便于排查错误。

日志文件路径遵循 DATA_DIR 定位（源码运行在项目 data/，exe 运行在 Internal/data/，升级不触碰）。
用 logging 标准库，同时输出到控制台与文件；日志文件按大小轮转避免无限膨胀。
"""
import logging
import os
from logging.handlers import RotatingFileHandler

from config.settings import DATA_DIR, LOG_LEVEL

_configured = False


def get_log_file_path():
    """日志文件路径：data/app.log"""
    return os.path.join(DATA_DIR, 'app.log')


def setup_logging():
    """初始化全局日志；重复调用不重复配置"""
    global _configured
    if _configured:
        return logging.getLogger('riskalertims')

    logger = logging.getLogger('riskalertims')
    logger.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.INFO))

    # 控制台输出
    console = logging.StreamHandler()
    console.setLevel(logging.WARNING)
    console.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))

    # 文件输出（按 5MB 轮转，保留 3 份）
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        file_handler = RotatingFileHandler(
            get_log_file_path(), maxBytes=5 * 1024 * 1024, backupCount=3, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(
            logging.Formatter('%(asctime)s [%(levelname)s] %(name)s: %(message)s'))
        logger.addHandler(file_handler)
    except (OSError, PermissionError):
        pass  # 目录不可写时仅控制台输出

    logger.addHandler(console)
    logger.propagate = False
    _configured = True

    logger.debug('日志系统初始化完成：%s', get_log_file_path())
    return logger


def get_logger():
    """获取全局日志器"""
    return setup_logging()
