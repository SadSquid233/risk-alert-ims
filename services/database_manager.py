"""多数据库管理器

管理 individual 方向的所有风险数据库（新建/打开/切换/删除），
始终只有一个数据库处于活动状态（见 config.active_db）。
数据库文件统一存放于 data/ 目录，命名遵循 INDIVIDUAL_DB_PREFIX 前缀，
非 individual 库（如 collective 库）不会被列入管理列表。
"""
import json
import os
import shutil
import sqlite3

from config import settings
from config.active_db import get_active_db_path
from config.active_db import reset as reset_active_db
from config.active_db import set_active_db_path
from repositories.schema import create_tables

# 校验 individual 库所需的最少表
REQUIRED_TABLES = {'entities', 'evidences'}


class DatabaseManager:
    def __init__(self):
        self._ensure_dirs()

    # ---------- 目录 ----------
    def _ensure_dirs(self):
        os.makedirs(settings.DATA_DIR, exist_ok=True)
        os.makedirs(settings.STORAGE_DIR, exist_ok=True)
        os.makedirs(settings.RECYCLE_BIN_DIR, exist_ok=True)

    # ---------- 库发现 ----------
    def list_databases(self):
        """列出 data/ 下所有 individual 方向的数据库文件（按文件名排序）"""
        databases = []
        if os.path.isdir(settings.DATA_DIR):
            for filename in sorted(os.listdir(settings.DATA_DIR)):
                if filename.startswith(settings.INDIVIDUAL_DB_PREFIX) and filename.endswith('.db'):
                    databases.append(os.path.join(settings.DATA_DIR, filename))
        return databases

    def is_valid_database(self, db_path):
        """校验是否为有效的 individual 数据库"""
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = {row[0] for row in cursor.fetchall()}
            conn.close()
            return REQUIRED_TABLES.issubset(tables)
        except Exception:
            return False

    # ---------- 新建 ----------
    @staticmethod
    def _sanitize_name(name):
        name = name.strip()
        name = ''.join(c for c in name if c not in r'\/:*?"<>|').strip()
        if not name:
            raise ValueError('数据库名称不能为空')
        return name

    @staticmethod
    def unique_path(base_path):
        """避免路径冲突：若存在则追加 _2、_3 ... 后缀"""
        if not os.path.exists(base_path):
            return base_path
        stem, ext = os.path.splitext(base_path)
        index = 2
        while os.path.exists('{}_{}{}'.format(stem, index, ext)):
            index += 1
        return '{}_{}{}'.format(stem, index, ext)

    @staticmethod
    def _normalize_stem(stem):
        """去掉历史 risk_alert_ 前缀，避免旧格式库名叠加新前缀"""
        if stem.startswith('risk_alert_'):
            stem = stem[len('risk_alert_'):]
        return stem

    def _dest_db_path(self, stem):
        """按 individual 命名规则生成目标库路径：缺前缀则补，自动避免重名"""
        stem = self._normalize_stem(stem)
        if not stem.startswith(settings.INDIVIDUAL_DB_PREFIX):
            stem = '{}_{}'.format(settings.INDIVIDUAL_DB_PREFIX, stem)
        return self.unique_path(os.path.join(settings.DATA_DIR, stem + '.db'))

    def _new_db_path(self, name):
        name = self._sanitize_name(name)
        base_path = os.path.join(
            settings.DATA_DIR, '{}_{}.db'.format(settings.INDIVIDUAL_DB_PREFIX, name))
        return self.unique_path(base_path)

    def create_database(self, name):
        """创建空数据库（自动建表），返回其路径"""
        db_path = self._new_db_path(name)
        create_tables(db_path)
        return db_path

    # ---------- 打开外部库 ----------
    def open_external_database(self, external_path):
        """将外部 .db 复制进数据目录统一管理，返回新路径（不直接引用原文件）"""
        if not os.path.exists(external_path):
            raise FileNotFoundError('文件不存在')
        if not self.is_valid_database(external_path):
            raise ValueError('不是有效的 individual 数据库文件')
        stem = os.path.splitext(os.path.basename(external_path))[0]
        dest_path = self._dest_db_path(stem)
        shutil.copy2(external_path, dest_path)
        return dest_path

    # ---------- 切换 ----------
    def switch_to(self, db_path):
        """切换活动库：立即生效，并记住为上次使用的库"""
        if not os.path.exists(db_path):
            raise ValueError('数据库文件不存在：{}'.format(db_path))
        set_active_db_path(db_path)
        self._save_last_used(os.path.basename(db_path))

    def get_active_db_path(self):
        """当前活动数据库路径（未显式切换时为默认库）"""
        return get_active_db_path()

    # ---------- 删除 ----------
    def delete_database(self, db_path):
        """删除数据库：将库文件与对应证据目录移入程序内回收站（可恢复）"""
        db_path = os.path.normpath(db_path)
        if not os.path.exists(db_path):
            raise ValueError('数据库文件不存在')

        # 库文件移入回收站
        trash_db = self.unique_path(
            os.path.join(settings.RECYCLE_BIN_DIR, os.path.basename(db_path)))
        shutil.move(db_path, trash_db)

        # 对应证据目录移入回收站
        evidence_dir = os.path.join(
            settings.STORAGE_DIR, 'evidence_' + self._db_stem(db_path))
        if os.path.exists(evidence_dir):
            trash_ev = self.unique_path(
                os.path.join(settings.RECYCLE_BIN_DIR, os.path.basename(evidence_dir)))
            shutil.move(evidence_dir, trash_ev)

        # 若删除的是当前活动库，回退到默认库
        if os.path.normpath(get_active_db_path()) == db_path:
            reset_active_db()
            self._save_last_used(os.path.basename(settings.DATABASE_PATH))
        return trash_db

    def rename_database(self, db_path, new_name):
        """重命名数据库：同步重命名库文件与对应证据目录，并保持其为活动库

        命名沿用 individual 前缀约定（individual_<新名称>.db），
        自动避免重名；默认数据库不可重命名（与删除规则一致）。
        """
        db_path = os.path.normpath(db_path)
        if not os.path.exists(db_path):
            raise ValueError('数据库文件不存在')
        if os.path.normpath(db_path) == os.path.normpath(settings.DATABASE_PATH):
            raise ValueError('默认数据库不可重命名')

        old_stem = self._db_stem(db_path)
        if not old_stem.startswith(settings.INDIVIDUAL_DB_PREFIX):
            raise ValueError('不是有效的 individual 数据库文件')

        new_name = self._sanitize_name(new_name)
        new_stem = '{}_{}'.format(settings.INDIVIDUAL_DB_PREFIX, new_name)
        if new_stem == old_stem:
            raise ValueError('新名称与原名称相同，无需重命名')

        new_path = self.unique_path(os.path.join(
            settings.DATA_DIR, new_stem + '.db'))

        # 证据目录与库文件名一一对应，必须同步改名
        old_evidence = os.path.join(settings.STORAGE_DIR, 'evidence_' + old_stem)
        new_evidence = os.path.join(settings.STORAGE_DIR, 'evidence_' + self._db_stem(new_path))
        if os.path.exists(new_evidence):
            raise ValueError('目标证据目录已存在：{}'.format(os.path.basename(new_evidence)))

        os.rename(db_path, new_path)
        try:
            if os.path.exists(old_evidence):
                os.rename(old_evidence, new_evidence)
        except Exception:
            # 证据目录改名失败时回滚库文件改名，避免数据半套状态
            os.rename(new_path, db_path)
            raise

        # 若重命名的是当前活动库，保持其活动状态并更新上次使用记录
        if os.path.normpath(get_active_db_path()) == db_path:
            set_active_db_path(new_path)
            self._save_last_used(os.path.basename(new_path))

        return new_path

    # ---------- 持久化 ----------
    def _load_config(self):
        try:
            with open(settings.DATABASE_CONFIG_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_last_used(self, filename):
        try:
            with open(settings.DATABASE_CONFIG_PATH, 'w', encoding='utf-8') as f:
                json.dump({'last_database': filename}, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def restore_last_used(self):
        """启动时恢复上次使用的库；配置失效时回退默认库"""
        config = self._load_config()
        filename = config.get('last_database')
        if filename:
            candidate = os.path.join(settings.DATA_DIR, filename)
            if os.path.exists(candidate):
                set_active_db_path(candidate)
                return
        set_active_db_path(settings.DATABASE_PATH)

    @staticmethod
    def _db_stem(db_path):
        return os.path.splitext(os.path.basename(db_path))[0]


# 全局单例：各 Repository / Service 通过它管理并读取当前活动库
database_manager = DatabaseManager()
