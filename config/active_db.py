"""当前活动数据库状态

由 services.database_manager 维护写入，各 Repository / Service 读取。
未显式切换时回退默认库，兼容原有单库行为，也便于单元测试隔离。
"""
import os

import config.settings as settings


_active_db_path = None


def get_active_db_path():
    """当前活动数据库路径；未切换时返回默认库路径"""
    return _active_db_path or settings.DATABASE_PATH


def get_active_storage_path():
    """当前活动数据库对应的证据存储目录（每库独立，避免实体 ID 冲突）"""
    if _active_db_path:
        return os.path.join(settings.STORAGE_DIR, 'evidence_' + _db_stem(_active_db_path))
    return settings.FILE_STORAGE_PATH


def get_active_db_name():
    """当前活动数据库文件名"""
    return os.path.basename(get_active_db_path())


def set_active_db_path(db_path):
    """切换活动数据库（由 DatabaseManager 调用）"""
    global _active_db_path
    _active_db_path = db_path


def reset():
    """重置为默认库（测试或删除活动库后使用）"""
    global _active_db_path
    _active_db_path = None


def _db_stem(db_path):
    return os.path.splitext(os.path.basename(db_path))[0]
