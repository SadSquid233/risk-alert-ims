import os
import shutil
import sqlite3
import zipfile
import tempfile
from config.settings import DATABASE_PATH, FILE_STORAGE_PATH


class DatabaseService:
    """数据库导入导出服务（zip格式：db文件 + evidence文件夹）"""

    def __init__(self, db_path=None, storage_path=None):
        self.db_path = db_path or DATABASE_PATH
        self.storage_path = storage_path or FILE_STORAGE_PATH

    def get_current_db_name(self):
        """获取当前使用的数据库名称"""
        return os.path.basename(self.db_path)

    def get_current_db_path(self):
        """获取当前数据库完整路径"""
        return self.db_path

    def export_database(self, target_zip_path, custom_name=None):
        """
        导出数据库及证据文件为 zip 压缩包
        zip 结构: {custom_name}.db + evidence/
        :param target_zip_path: 目标 zip 文件路径
        :param custom_name: 自定义名称，用于重命名 db 文件名
        """
        if not os.path.exists(self.db_path):
            raise FileNotFoundError('当前数据库文件不存在')

        # 确定自定义名称
        if not custom_name:
            custom_name = os.path.splitext(os.path.basename(self.db_path))[0]

        # 确保目标目录存在
        target_dir = os.path.dirname(target_zip_path)
        if target_dir and not os.path.exists(target_dir):
            os.makedirs(target_dir)

        # 创建临时目录
        temp_dir = tempfile.mkdtemp(prefix='risk_alert_export_')
        try:
            # 1. 复制数据库文件，使用自定义名称
            db_filename = f'{custom_name}.db'
            temp_db_path = os.path.join(temp_dir, db_filename)
            source_conn = sqlite3.connect(self.db_path)
            target_conn = sqlite3.connect(temp_db_path)
            try:
                source_conn.backup(target_conn)
            finally:
                target_conn.close()
                source_conn.close()

            # 2. 复制证据文件目录
            temp_evidence_dir = os.path.join(temp_dir, 'evidence')
            if os.path.exists(self.storage_path):
                shutil.copytree(self.storage_path, temp_evidence_dir)
            else:
                os.makedirs(temp_evidence_dir)

            # 3. 打包为 zip
            with zipfile.ZipFile(target_zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                zf.write(temp_db_path, db_filename)
                for root, dirs, files in os.walk(temp_evidence_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        arcname = os.path.relpath(file_path, temp_dir)
                        zf.write(file_path, arcname)

        finally:
            # 清理临时目录
            shutil.rmtree(temp_dir, ignore_errors=True)

        return True

    def import_database(self, source_zip_path):
        """
        从 zip 压缩包导入数据库及证据文件
        :param source_zip_path: 源 zip 文件路径
        :return: 导入的数据库名称
        """
        if not os.path.exists(source_zip_path):
            raise FileNotFoundError('源文件不存在')

        # 验证是否为有效的 zip 文件
        if not zipfile.is_zipfile(source_zip_path):
            raise ValueError('源文件不是有效的 zip 压缩包')

        # 解压到临时目录
        temp_dir = tempfile.mkdtemp(prefix='risk_alert_import_')
        try:
            with zipfile.ZipFile(source_zip_path, 'r') as zf:
                zf.extractall(temp_dir)

            # 查找 zip 中的 db 文件
            db_files = [f for f in os.listdir(temp_dir)
                        if f.endswith('.db') and os.path.isfile(os.path.join(temp_dir, f))]
            if not db_files:
                raise ValueError('压缩包中未找到数据库文件')

            extracted_db_path = os.path.join(temp_dir, db_files[0])
            imported_db_name = db_files[0]

            # 验证数据库文件
            valid, msg = self.validate_database(extracted_db_path)
            if not valid:
                raise ValueError(msg)

            # 查找 zip 中的 evidence 文件夹
            extracted_evidence_path = os.path.join(temp_dir, 'evidence')
            has_evidence = os.path.exists(extracted_evidence_path) and os.path.isdir(extracted_evidence_path)

            # 备份当前数据库和证据文件
            db_backup = self.db_path + '.bak'
            evidence_backup = self.storage_path + '.bak'

            if os.path.exists(self.db_path):
                shutil.copy2(self.db_path, db_backup)
            if os.path.exists(self.storage_path):
                shutil.copytree(self.storage_path, evidence_backup)

            try:
                # 替换数据库文件
                shutil.copy2(extracted_db_path, self.db_path)

                # 替换证据文件目录
                if os.path.exists(self.storage_path):
                    shutil.rmtree(self.storage_path)
                if has_evidence:
                    shutil.copytree(extracted_evidence_path, self.storage_path)
                else:
                    os.makedirs(self.storage_path)

            except Exception:
                # 恢复备份
                if os.path.exists(db_backup):
                    shutil.copy2(db_backup, self.db_path)
                if os.path.exists(evidence_backup):
                    if os.path.exists(self.storage_path):
                        shutil.rmtree(self.storage_path)
                    shutil.copytree(evidence_backup, self.storage_path)
                raise
            finally:
                # 清理备份
                if os.path.exists(db_backup):
                    os.remove(db_backup)
                if os.path.exists(evidence_backup):
                    shutil.rmtree(evidence_backup, ignore_errors=True)

            return imported_db_name

        finally:
            # 清理临时目录
            shutil.rmtree(temp_dir, ignore_errors=True)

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
