import os
import shutil
import sqlite3
import zipfile
import tempfile
from config.settings import DATABASE_PATH, FILE_STORAGE_PATH, BASE_DIR


class DatabaseService:
    def __init__(self):
        self.db_path = DATABASE_PATH
        self.storage_path = FILE_STORAGE_PATH
        self.data_dir = os.path.dirname(self.db_path)
        self.temp_base_dir = os.path.join(self.data_dir, 'temp_import')
        self._ensure_dirs()

    def _ensure_dirs(self):
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(os.path.dirname(self.storage_path), exist_ok=True)
        os.makedirs(self.temp_base_dir, exist_ok=True)

    def get_database_name(self):
        return os.path.basename(self.db_path)

    def export_database(self, export_path, custom_name=None):
        if custom_name:
            db_filename = custom_name + '.db'
        else:
            db_filename = os.path.basename(self.db_path)

        temp_dir = tempfile.mkdtemp(dir=self.temp_base_dir)
        try:
            temp_db_path = os.path.join(temp_dir, db_filename)
            src_conn = sqlite3.connect(self.db_path)
            dst_conn = sqlite3.connect(temp_db_path)
            src_conn.backup(dst_conn)
            src_conn.close()
            dst_conn.close()

            evidence_dir_name = 'evidence'
            temp_evidence_path = os.path.join(temp_dir, evidence_dir_name)
            if os.path.exists(self.storage_path) and os.listdir(self.storage_path):
                shutil.copytree(self.storage_path, temp_evidence_path)

            with zipfile.ZipFile(export_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                zf.write(temp_db_path, db_filename)
                if os.path.exists(temp_evidence_path):
                    for root, dirs, files in os.walk(temp_evidence_path):
                        for f in files:
                            file_path = os.path.join(root, f)
                            arcname = os.path.join(
                                evidence_dir_name,
                                os.path.relpath(file_path, temp_evidence_path)
                            )
                            zf.write(file_path, arcname)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def preview_import(self, zip_path):
        if not os.path.exists(zip_path):
            raise FileNotFoundError('文件不存在')

        if not zipfile.is_zipfile(zip_path):
            raise ValueError('不是有效的 zip 压缩包')

        temp_dir = tempfile.mkdtemp(dir=self.temp_base_dir)
        try:
            with zipfile.ZipFile(zip_path, 'r') as zf:
                db_files = [f for f in zf.namelist() if f.endswith('.db') and '/' not in f]
                if not db_files:
                    raise ValueError('压缩包中未找到数据库文件')

                zf.extractall(temp_dir)

            db_filename = db_files[0]
            extracted_db_path = os.path.join(temp_dir, db_filename)

            if not self._validate_database(extracted_db_path):
                raise ValueError('数据库文件无效或缺少必要的表')

            entity_count, evidence_count = self._count_records(extracted_db_path)

            evidence_dir = os.path.join(temp_dir, 'evidence')
            file_count = 0
            if os.path.exists(evidence_dir):
                for _, _, files in os.walk(evidence_dir):
                    file_count += len(files)

            return {
                'db_filename': db_filename,
                'entity_count': entity_count,
                'evidence_count': evidence_count,
                'file_count': file_count,
                'has_evidence': os.path.exists(evidence_dir)
            }
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def import_database(self, zip_path):
        if not os.path.exists(zip_path):
            raise FileNotFoundError('文件不存在')

        if not zipfile.is_zipfile(zip_path):
            raise ValueError('不是有效的 zip 压缩包')

        temp_dir = tempfile.mkdtemp(dir=self.temp_base_dir)
        db_backup_path = None
        old_evidence_path = None

        try:
            with zipfile.ZipFile(zip_path, 'r') as zf:
                db_files = [f for f in zf.namelist() if f.endswith('.db') and '/' not in f]
                if not db_files:
                    raise ValueError('压缩包中未找到数据库文件')

                zf.extractall(temp_dir)

            db_filename = db_files[0]
            extracted_db_path = os.path.join(temp_dir, db_filename)

            if not self._validate_database(extracted_db_path):
                raise ValueError('数据库文件无效或缺少必要的表')

            db_backup_path = self.db_path + '.bak'
            if os.path.exists(self.db_path):
                shutil.copy2(self.db_path, db_backup_path)

            extracted_evidence_path = os.path.join(temp_dir, 'evidence')
            has_evidence = os.path.exists(extracted_evidence_path)

            if os.path.exists(self.storage_path):
                old_evidence_path = self.storage_path + '_old'
                if os.path.exists(old_evidence_path):
                    shutil.rmtree(old_evidence_path, ignore_errors=True)
                os.rename(self.storage_path, old_evidence_path)

            try:
                if has_evidence:
                    os.rename(extracted_evidence_path, self.storage_path)
                else:
                    os.makedirs(self.storage_path, exist_ok=True)

                shutil.copy2(extracted_db_path, self.db_path)

            except Exception:
                if old_evidence_path and os.path.exists(old_evidence_path):
                    if os.path.exists(self.storage_path):
                        shutil.rmtree(self.storage_path, ignore_errors=True)
                    os.rename(old_evidence_path, self.storage_path)
                    old_evidence_path = None

                if db_backup_path and os.path.exists(db_backup_path):
                    shutil.copy2(db_backup_path, self.db_path)

                raise

            if old_evidence_path and os.path.exists(old_evidence_path):
                shutil.rmtree(old_evidence_path, ignore_errors=True)
                old_evidence_path = None

            if db_backup_path and os.path.exists(db_backup_path):
                os.remove(db_backup_path)
                db_backup_path = None

        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

            if old_evidence_path and os.path.exists(old_evidence_path):
                shutil.rmtree(old_evidence_path, ignore_errors=True)

            if db_backup_path and os.path.exists(db_backup_path):
                try:
                    os.remove(db_backup_path)
                except OSError:
                    pass

    def _validate_database(self, db_path):
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]
            conn.close()
            required = {'users', 'entities', 'evidences'}
            return required.issubset(set(tables))
        except Exception:
            return False

    def _count_records(self, db_path):
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM entities')
        entity_count = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM evidences')
        evidence_count = cursor.fetchone()[0]
        conn.close()
        return entity_count, evidence_count
