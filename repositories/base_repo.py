import sqlite3
import os
import re
from datetime import datetime
from config.settings import DATABASE_PATH


class BaseRepository:
    """数据库基类：管理数据库连接、表初始化和通用查询方法"""

    def __init__(self, db_path=None):
        self.db_path = db_path or DATABASE_PATH
        self._ensure_database_dir()
        self._init_tables()

    def _ensure_database_dir(self):
        """确保数据库目录存在"""
        db_dir = os.path.dirname(self.db_path)
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir)

    def _init_tables(self):
        """初始化所有数据库表"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS entities (
                    id TEXT PRIMARY KEY,
                    nickname TEXT NOT NULL,
                    real_name TEXT,
                    entity_type TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    scope_detail TEXT,
                    description TEXT,
                    threat_level TEXT DEFAULT 'unrated',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS evidences (
                    id TEXT PRIMARY KEY,
                    entity_id TEXT NOT NULL,
                    severity TEXT DEFAULT 'moderate',
                    legal_score REAL,
                    moral_score REAL,
                    reviewer_scores TEXT DEFAULT '[]',
                    source TEXT NOT NULL,
                    tags TEXT DEFAULT '[]',
                    related_entity_id TEXT,
                    file_path TEXT,
                    file_metadata TEXT DEFAULT '{}',
                    description TEXT,
                    status TEXT DEFAULT 'pending',
                    baseline TEXT DEFAULT 'china',
                    collected_at TEXT NOT NULL,
                    FOREIGN KEY (entity_id) REFERENCES entities(id),
                    FOREIGN KEY (related_entity_id) REFERENCES entities(id)
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT DEFAULT 'viewer',
                    created_at TEXT NOT NULL,
                    last_login TEXT
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS baselines (
                    id TEXT PRIMARY KEY,
                    code TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    legal_description TEXT,
                    moral_description TEXT,
                    is_default INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                )
            ''')

            # 证据评审表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS reviews (
                    id TEXT PRIMARY KEY,
                    evidence_id TEXT NOT NULL,
                    reviewer_id TEXT NOT NULL,
                    reviewer_name TEXT NOT NULL,
                    moral_score REAL NOT NULL,
                    comment TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (evidence_id) REFERENCES evidences(id),
                    FOREIGN KEY (reviewer_id) REFERENCES users(id)
                )
            ''')

            # 驳回待定：被驳回证据的备份
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS rejected_evidences (
                    id TEXT PRIMARY KEY,
                    entity_id TEXT NOT NULL,
                    severity TEXT DEFAULT 'moderate',
                    legal_score REAL,
                    moral_score REAL,
                    reviewer_scores TEXT DEFAULT '[]',
                    source TEXT NOT NULL,
                    tags TEXT DEFAULT '[]',
                    related_entity_id TEXT,
                    file_path TEXT,
                    file_metadata TEXT DEFAULT '{}',
                    description TEXT NOT NULL,
                    status TEXT DEFAULT 'pending',
                    baseline TEXT DEFAULT 'china',
                    collected_at TEXT NOT NULL,
                    rejected_at TEXT NOT NULL,
                    rejected_by TEXT NOT NULL
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS rejected_reviews (
                    id TEXT PRIMARY KEY,
                    evidence_id TEXT NOT NULL,
                    reviewer_id TEXT NOT NULL,
                    reviewer_name TEXT NOT NULL,
                    moral_score REAL NOT NULL,
                    comment TEXT,
                    created_at TEXT NOT NULL
                )
            ''')

            self._insert_default_baselines(cursor)
            self._insert_default_admin(cursor)

            conn.commit()

    def _insert_default_baselines(self, cursor):
        """插入默认法律/道德基准"""
        cursor.execute('SELECT COUNT(*) FROM baselines')
        if cursor.fetchone()[0] == 0:
            from models import Baseline
            default_baselines = [
                Baseline(
                    code='china',
                    name='中国基准',
                    legal_description='基于中华人民共和国法律体系的法律评定标准',
                    moral_description='基于中国传统文化和社会公序良俗的道德评定标准',
                    is_default=True
                ),
                Baseline(
                    code='international',
                    name='国际通用基准',
                    legal_description='基于国际法和国际公约的法律评定标准',
                    moral_description='基于普遍人权和国际公认道德准则的评定标准',
                    is_default=False
                )
            ]
            for baseline in default_baselines:
                cursor.execute('''
                    INSERT INTO baselines (id, code, name, legal_description, moral_description, is_default, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    baseline.id, baseline.code, baseline.name,
                    baseline.legal_description, baseline.moral_description,
                    1 if baseline.is_default else 0, baseline.created_at
                ))

    def _insert_default_admin(self, cursor):
        """插入默认管理员账号"""
        cursor.execute('SELECT COUNT(*) FROM users')
        if cursor.fetchone()[0] == 0:
            import hashlib
            from models import User
            default_password = hashlib.sha256('admin123'.encode()).hexdigest()
            admin = User(username='admin', password_hash=default_password, role='admin')
            cursor.execute('''
                INSERT INTO users (id, username, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?)
            ''', (admin.id, admin.username, admin.password_hash, admin.role, admin.created_at))

    def _execute_query(self, query, params=None, fetch_all=False):
        """执行查询并返回结果"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            conn.create_function('REGEXP', 2, lambda p, t: re.search(p, t) is not None if t else False)
            cursor = conn.cursor()
            cursor.execute(query, params or [])
            if fetch_all:
                return cursor.fetchall()
            return cursor.fetchone()

    def _execute_update(self, query, params=None):
        """执行更新操作并返回影响行数"""
        with sqlite3.connect(self.db_path) as conn:
            conn.create_function('REGEXP', 2, lambda p, t: re.search(p, t) is not None if t else False)
            cursor = conn.cursor()
            cursor.execute(query, params or [])
            conn.commit()
            return cursor.rowcount
