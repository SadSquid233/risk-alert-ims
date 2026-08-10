"""风险数据库表结构定义与建库函数

供 BaseRepository（初始化/补全表）与 DatabaseManager（新建空库）共用。
账号已全局化（见 repositories.account_repo），风险库不再写入任何账号。
individual 与 collective 平台数据库互不混用（见 DatabaseService 平台校验），
因此不做任何旧格式兼容迁移。
"""
import sqlite3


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


def create_tables(db_path):
    """初始化风险数据库表结构（不写入任何账号）"""
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        for ddl in SCHEMA_DDL:
            cursor.execute(ddl)
        conn.commit()
    finally:
        conn.close()
