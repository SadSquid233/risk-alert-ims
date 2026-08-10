"""风险数据库表结构定义与建库函数

供 BaseRepository（初始化/补全表）与 DatabaseManager（新建空库）共用。
账号已全局化（见 repositories.account_repo），风险库不再写入任何账号。
"""
import sqlite3

from models import Baseline


# 风险数据库全部表结构（与历史格式保持一致，便于导入导出兼容）
SCHEMA_DDL = [
    '''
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
    ''',
    '''
    CREATE TABLE IF NOT EXISTS evidences (
        id TEXT PRIMARY KEY,
        entity_id TEXT NOT NULL,
        severity TEXT DEFAULT 'moderate',
        legal_score REAL,
        moral_score REAL,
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
    ''',
    '''
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT DEFAULT 'viewer',
        created_at TEXT NOT NULL,
        last_login TEXT
    )
    ''',
    '''
    CREATE TABLE IF NOT EXISTS baselines (
        id TEXT PRIMARY KEY,
        code TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        legal_description TEXT,
        moral_description TEXT,
        is_default INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    )
    ''',
    # 驳回待定：被驳回证据的备份
    '''
    CREATE TABLE IF NOT EXISTS rejected_evidences (
        id TEXT PRIMARY KEY,
        entity_id TEXT NOT NULL,
        severity TEXT DEFAULT 'moderate',
        legal_score REAL,
        moral_score REAL,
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
    ''',
    # 重复证据记录：数据库并入时发现的重复证据，供后期人员处理
    '''
    CREATE TABLE IF NOT EXISTS duplicate_evidences (
        id TEXT PRIMARY KEY,
        imported_evidence_id TEXT NOT NULL,
        existing_evidence_id TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        source TEXT,
        description TEXT,
        file_hash TEXT,
        imported_from TEXT,
        merged_at TEXT NOT NULL
    )
    ''',
]

# 默认法律/道德基准
DEFAULT_BASELINES = [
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


def create_tables(db_path):
    """初始化风险数据库表结构与默认基准（不写入任何账号）"""
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        for ddl in SCHEMA_DDL:
            cursor.execute(ddl)
        _insert_default_baselines(cursor)
        conn.commit()
    finally:
        conn.close()


def _insert_default_baselines(cursor):
    cursor.execute('SELECT COUNT(*) FROM baselines')
    if cursor.fetchone()[0] == 0:
        for baseline in DEFAULT_BASELINES:
            cursor.execute('''
                INSERT INTO baselines (id, code, name, legal_description, moral_description, is_default, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                baseline.id, baseline.code, baseline.name,
                baseline.legal_description, baseline.moral_description,
                1 if baseline.is_default else 0, baseline.created_at
            ))
