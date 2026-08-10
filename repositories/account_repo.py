"""全局账户库：与风险数据库完全解耦的系统级账号存储

账号、密码、角色全局唯一，对所有风险数据库统一生效。
当前采用「全局统一角色」模型；预留按库分配角色的扩展空间。
"""
import os
import sqlite3

import config.settings as settings
from models.user import User
from repositories.user_repo import UserRepository


class AccountRepository(UserRepository):
    """全局账户库操作（复用 UserRepository 的用户 SQL 方法）"""

    def __init__(self, db_path=None):
        self.db_path = db_path or settings.ACCOUNTS_DB_PATH
        is_new = not os.path.exists(self.db_path)
        self._ensure_database_dir()
        self._init_accounts_table()
        if is_new:
            if not self._migrate_legacy_users():
                self._seed_default_admin()

    def _init_accounts_table(self):
        """账户库仅包含 users 表，不创建任何风险库表"""
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT DEFAULT 'viewer',
                    created_at TEXT NOT NULL,
                    last_login TEXT
                )
            ''')
            conn.commit()
        finally:
            conn.close()

    def _migrate_legacy_users(self):
        """首次创建账户库时，从默认风险数据库迁移既有账号（一次性）"""
        if not os.path.exists(settings.DATABASE_PATH):
            return False
        conn = None
        try:
            conn = sqlite3.connect(settings.DATABASE_PATH)
            conn.row_factory = sqlite3.Row
            tables = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            if 'users' not in tables:
                return False
            rows = conn.execute('SELECT * FROM users').fetchall()
        except Exception:
            return False
        finally:
            if conn:
                conn.close()

        if not rows:
            return False
        for row in rows:
            user = User.from_dict(dict(row))
            if not self.get_user_by_username(user.username):
                self.create_user(user)
        return True

    def _seed_default_admin(self):
        """无可迁移账号时，写入默认管理员"""
        import hashlib
        default_password = hashlib.sha256('admin123'.encode()).hexdigest()
        admin = User(username='admin', password_hash=default_password, role='admin')
        self.create_user(admin)
