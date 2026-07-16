import os
import shutil
import sqlite3
from config.settings import DATABASE_PATH


class DatabaseService:
    """数据库导入导出服务"""

    def __init__(self, db_path=None):
        self.db_path = db_path or DATABASE_PATH

    def get_current_db_name(self):
        """获取当前使用的数据库名称"""
        return os.path.basename(self.db_path)

    def get_current_db_path(self):
        """获取当前数据库完整路径"""
        return self.db_path

    def export_database(self, target_path):
        """导出数据库到指定路径"""
        if not os.path.exists(self.db_path):
            raise FileNotFoundError('当前数据库文件不存在')

        # 确保目标目录存在
        target_dir = os.path.dirname(target_path)
        if target_dir and not os.path.exists(target_dir):
            os.makedirs(target_dir)

        # 使用 SQLite 备份 API，确保数据一致性
        source = sqlite3.connect(self.db_path)
        target = sqlite3.connect(target_path)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

        return True

    def import_database(self, source_path):
        """从指定路径导入数据库，替换当前数据库"""
        if not os.path.exists(source_path):
            raise FileNotFoundError('源数据库文件不存在')

        # 验证是否为有效的 SQLite 数据库
        try:
            conn = sqlite3.connect(source_path)
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = cursor.fetchall()
            conn.close()
            if not tables:
                raise ValueError('源文件不是有效的数据库（无任何表）')
        except sqlite3.DatabaseError:
            raise ValueError('源文件不是有效的 SQLite 数据库')

        # 备份当前数据库
        backup_path = self.db_path + '.bak'
        if os.path.exists(self.db_path):
            shutil.copy2(self.db_path, backup_path)

        try:
            # 复制源文件到目标位置
            shutil.copy2(source_path, self.db_path)
        except Exception:
            # 恢复备份
            if os.path.exists(backup_path):
                shutil.copy2(backup_path, self.db_path)
            raise
        finally:
            # 清理备份
            if os.path.exists(backup_path):
                os.remove(backup_path)

        return True

    def validate_database(self, db_path=None):
        """验证数据库文件是否有效"""
        path = db_path or self.db_path
        if not os.path.exists(path):
            return False, '数据库文件不存在'

        try:
            conn = sqlite3.connect(path)
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = cursor.fetchall()
            conn.close()

            required_tables = {'entities', 'evidences', 'users', 'baselines'}
            existing_tables = {t[0] for t in tables}

            if not required_tables.issubset(existing_tables):
                missing = required_tables - existing_tables
                return False, f'数据库缺少必要的表: {", ".join(missing)}'

            return True, '数据库验证通过'
        except sqlite3.DatabaseError as e:
            return False, f'数据库文件无效: {str(e)}'
