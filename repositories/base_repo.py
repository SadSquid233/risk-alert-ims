import sqlite3
import os
import re
from config.active_db import get_active_db_path
from repositories.schema import create_tables


class BaseRepository:
    """数据库基类：管理数据库连接、表初始化和通用查询方法
    默认绑定当前活动数据库（由 DatabaseManager 统一管理）"""

    def __init__(self, db_path=None):
        self.db_path = db_path or get_active_db_path()
        self._ensure_database_dir()
        self._init_tables()

    def _ensure_database_dir(self):
        """确保数据库目录存在"""
        db_dir = os.path.dirname(self.db_path)
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir)

    def _init_tables(self):
        """初始化风险库表结构与兼容迁移（账号已全局化，不再向风险库写入账号）"""
        create_tables(self.db_path)

    def _execute_query(self, query, params=None, fetch_all=False):
        """执行查询并返回结果"""
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            conn.create_function('REGEXP', 2, lambda p, t: re.search(p, t) is not None if t else False)
            cursor = conn.cursor()
            cursor.execute(query, params or [])
            if fetch_all:
                return cursor.fetchall()
            return cursor.fetchone()
        finally:
            conn.close()

    def _execute_update(self, query, params=None):
        """执行更新操作并返回影响行数"""
        conn = sqlite3.connect(self.db_path)
        try:
            conn.create_function('REGEXP', 2, lambda p, t: re.search(p, t) is not None if t else False)
            cursor = conn.cursor()
            cursor.execute(query, params or [])
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()
