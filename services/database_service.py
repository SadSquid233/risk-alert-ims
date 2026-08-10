import json
import os
import shutil
import sqlite3
import uuid
import zipfile
import tempfile
from datetime import datetime
from models.entity import Entity
from models.evidence import Evidence
from repositories.database_repo import DatabaseRepository
from config import settings
from config.active_db import get_active_db_path, get_active_storage_path
from services.database_manager import database_manager
from services.entity_service import EntityService


class DatabaseService:
    """数据库导入导出服务：始终绑定当前活动数据库"""

    def __init__(self, db_path=None, storage_path=None):
        self.db_path = db_path or get_active_db_path()
        self.storage_path = storage_path or get_active_storage_path()
        self.data_dir = settings.DATA_DIR
        self.temp_base_dir = os.path.join(self.data_dir, 'temp_import')
        self._ensure_dirs()

    def _ensure_dirs(self):
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(settings.STORAGE_DIR, exist_ok=True)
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
        """替换当前活动数据库及对应证据目录（原“导入”语义）"""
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

    def import_database_as_new(self, zip_path):
        """将 zip 解包后作为新库加入 data/ 目录，返回新库路径（不影响当前库）"""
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

            # 复制库文件进 data/（遵循 individual 命名规则，自动避免重名）
            stem = os.path.splitext(db_filename)[0]
            dest_db = database_manager.unique_path(os.path.join(
                settings.DATA_DIR,
                '{}_{}.db'.format(settings.INDIVIDUAL_DB_PREFIX, stem)
            ))
            shutil.copy2(extracted_db_path, dest_db)

            # 复制对应证据目录
            dest_stem = os.path.splitext(os.path.basename(dest_db))[0]
            dest_evidence = os.path.join(settings.STORAGE_DIR, 'evidence_' + dest_stem)
            extracted_evidence = os.path.join(temp_dir, 'evidence')
            if os.path.exists(extracted_evidence):
                shutil.copytree(extracted_evidence, dest_evidence)
            else:
                os.makedirs(dest_evidence, exist_ok=True)

            return dest_db
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def merge_import(self, zip_path):
        """将 zip 数据库包并入当前活动数据库。

        实体查重：按「昵称+类型+领域」或「真名（非空）」判定，任一命中即视为已存在，
                  已存在实体跳过、其证据并入当前库同名实体；
        证据查重：带文件证据按文件内容哈希判定重复——重复证据仍并入，
                  并记录到当前库的 duplicate_evidences 表供后期人员处理；
        被驳回证据一并并入。
        """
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

            evidence_dir = os.path.join(temp_dir, 'evidence')
            db_repo = DatabaseRepository()
            entity_service = EntityService()

            # 读取 zip 库数据
            conn = sqlite3.connect(extracted_db_path)
            conn.row_factory = sqlite3.Row
            zip_entities = [dict(r) for r in conn.execute('SELECT * FROM entities')]
            zip_evidences = [dict(r) for r in conn.execute('SELECT * FROM evidences')]
            zip_rejected = [dict(r) for r in conn.execute('SELECT * FROM rejected_evidences')]
            conn.close()

            # 当前库实体索引
            key_to_id = {}          # (昵称, 类型, 领域) -> 实体ID
            realname_to_ids = {}    # 真名 -> [实体ID]
            for ent in db_repo.get_all_entities():
                key_to_id.setdefault((ent.nickname, ent.entity_type, ent.scope), ent.id)
                if ent.real_name:
                    realname_to_ids.setdefault(ent.real_name, []).append(ent.id)

            # 当前库证据文件哈希索引
            hash_index = {}  # 文件哈希 -> (证据ID, 实体ID)
            rows = db_repo._execute_query(
                'SELECT id, entity_id, file_metadata FROM evidences', fetch_all=True)
            for row in rows:
                meta = row['file_metadata']
                if isinstance(meta, str):
                    try:
                        meta = json.loads(meta)
                    except ValueError:
                        meta = {}
                file_hash = (meta or {}).get('hash')
                if file_hash:
                    hash_index[file_hash] = (row['id'], row['entity_id'])

            id_map = {}            # zip实体ID -> 当前库实体ID
            skipped_entities = []  # 已存在而跳过的实体昵称
            imported_entity_count = 0

            # 1. 实体
            for row in zip_entities:
                ent = Entity.from_dict(row)
                existing_id = self._match_existing_entity(ent, key_to_id, realname_to_ids)
                if existing_id:
                    id_map[ent.id] = existing_id
                    skipped_entities.append(ent.nickname)
                else:
                    db_repo.create_entity(ent)
                    id_map[ent.id] = ent.id
                    key_to_id.setdefault((ent.nickname, ent.entity_type, ent.scope), ent.id)
                    if ent.real_name:
                        realname_to_ids.setdefault(ent.real_name, []).append(ent.id)
                    imported_entity_count += 1

            # 2. 证据（实体ID与关联实体ID均映射到当前库）
            imported_evidence_count = 0
            duplicate_records = []  # (imported_id, existing_id, entity_id, source, description, file_hash)
            affected_entity_ids = set()

            for row in zip_evidences:
                ev = Evidence.from_dict(row)
                original_entity_id = ev.entity_id
                ev.entity_id = id_map.get(ev.entity_id, ev.entity_id)
                if ev.related_entity_id:
                    ev.related_entity_id = id_map.get(ev.related_entity_id, ev.related_entity_id)

                meta = ev.file_metadata or {}
                file_hash = meta.get('hash')

                # 带文件证据：复制文件（文件名即内容哈希，重复时覆盖同名文件，无副作用）
                if ev.file_path:
                    src_file = os.path.join(evidence_dir, original_entity_id, ev.file_path)
                    if os.path.exists(src_file):
                        dest_dir = os.path.join(self.storage_path, ev.entity_id)
                        os.makedirs(dest_dir, exist_ok=True)
                        shutil.copy2(src_file, os.path.join(dest_dir, ev.file_path))

                        if file_hash and file_hash in hash_index:
                            existing_id, _ = hash_index[file_hash]
                            duplicate_records.append((
                                ev.id, existing_id, ev.entity_id,
                                ev.source, ev.description, file_hash
                            ))
                        if file_hash:
                            hash_index[file_hash] = (ev.id, ev.entity_id)

                db_repo.create_evidence(ev)
                imported_evidence_count += 1
                affected_entity_ids.add(ev.entity_id)

            # 3. 重复证据记录写入当前库的重复证据表
            for imported_id, existing_id, entity_id, source, description, file_hash in duplicate_records:
                db_repo._execute_update('''
                    INSERT INTO duplicate_evidences (
                        id, imported_evidence_id, existing_evidence_id, entity_id,
                        source, description, file_hash, imported_from, merged_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    str(uuid.uuid4()), imported_id, existing_id, entity_id,
                    source, description, file_hash, db_filename,
                    datetime.now().isoformat()
                ))

            # 4. 被驳回证据一并并入（保留原驳回信息）
            imported_rejected_count = 0
            for row in zip_rejected:
                r = dict(row)
                original_entity_id = r['entity_id']
                r['entity_id'] = id_map.get(r['entity_id'], r['entity_id'])
                if r.get('related_entity_id'):
                    r['related_entity_id'] = id_map.get(r['related_entity_id'], r['related_entity_id'])
                if r.get('file_path'):
                    src_file = os.path.join(evidence_dir, original_entity_id, r['file_path'])
                    if os.path.exists(src_file):
                        dest_dir = os.path.join(self.storage_path, r['entity_id'])
                        os.makedirs(dest_dir, exist_ok=True)
                        shutil.copy2(src_file, os.path.join(dest_dir, r['file_path']))
                self._insert_rejected_evidence(db_repo, r)
                imported_rejected_count += 1
                affected_entity_ids.add(r['entity_id'])

            # 5. 刷新受影响实体的威胁等级
            for entity_id in affected_entity_ids:
                entity_service.refresh_threat_level(entity_id)

            return {
                'imported_from': db_filename,
                'imported_entity_count': imported_entity_count,
                'skipped_entity_names': skipped_entities,
                'imported_evidence_count': imported_evidence_count,
                'duplicate_evidence_count': len(duplicate_records),
                'imported_rejected_count': imported_rejected_count,
            }
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @staticmethod
    def _match_existing_entity(ent, key_to_id, realname_to_ids):
        """实体查重：昵称+类型+领域 或 真名（非空）任一命中即视为已存在"""
        entity_id = key_to_id.get((ent.nickname, ent.entity_type, ent.scope))
        if entity_id:
            return entity_id
        if ent.real_name:
            ids = realname_to_ids.get(ent.real_name)
            if ids:
                return ids[0]
        return None

    @staticmethod
    def _insert_rejected_evidence(db_repo, data):
        """直接写入被驳回证据（保留原驳回时间与驳回人）"""
        db_repo._execute_update('''
            INSERT INTO rejected_evidences (
                id, entity_id, severity, legal_score, moral_score,
                source, tags, related_entity_id, file_path, file_metadata, description,
                status, baseline, collected_at, rejected_at, rejected_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            data['id'], data['entity_id'], data.get('severity', 'moderate'),
            data.get('legal_score'), data.get('moral_score'),
            data.get('source'), data.get('tags', '[]'), data.get('related_entity_id'),
            data.get('file_path'), data.get('file_metadata', '{}'), data.get('description', ''),
            data.get('status', 'pending'), data.get('baseline', 'china'),
            data.get('collected_at'), data.get('rejected_at'), data.get('rejected_by')
        ))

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
