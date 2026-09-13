import os
import shutil
import hashlib
import json
from datetime import datetime

import config.settings as settings
from config.active_db import get_active_storage_path
from config.settings import MAX_FILE_SIZE


class FileStorageRepository:
    """证据文件存储：绑定当前活动数据库对应的证据目录（每库独立）"""

    STAGING_INDEX = 'index.json'

    def __init__(self, storage_path=None):
        self.storage_path = storage_path or get_active_storage_path()
        self._ensure_storage_dir()

    def _ensure_storage_dir(self):
        if not os.path.exists(self.storage_path):
            os.makedirs(self.storage_path)

    def _get_entity_dir(self, entity_id):
        return os.path.join(self.storage_path, entity_id)

    def _generate_file_hash(self, file_path):
        sha256_hash = hashlib.sha256()
        with open(file_path, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha256_hash.update(chunk)
        return sha256_hash.hexdigest()

    def save_file(self, entity_id, file_path, original_filename, cut=False):
        if self.is_inside_storage(file_path):
            # 存储目录内的文件已经是程序管理的证据文件，不允许再当作新证据导入
            raise ValueError('该文件已位于证据存储目录中，不能再次作为证据文件导入')

        entity_dir = self._get_entity_dir(entity_id)
        if not os.path.exists(entity_dir):
            os.makedirs(entity_dir)

        file_size = os.path.getsize(file_path)
        if file_size > MAX_FILE_SIZE:
            limit_mb = MAX_FILE_SIZE / 1024 / 1024
            if limit_mb >= 1024:
                limit_text = f'{limit_mb / 1024:.0f} GB'
            else:
                limit_text = f'{limit_mb:.0f} MB'
            raise ValueError(f'文件大小超过允许的最大值 {limit_text}')

        file_hash = self._generate_file_hash(file_path)
        _, ext = os.path.splitext(original_filename)
        new_filename = f'{file_hash}{ext}'
        destination_path = os.path.join(entity_dir, new_filename)

        if cut:
            # 剪切：移动源文件到证据目录，原文件被移除
            shutil.move(file_path, destination_path)
        else:
            # 复制：保留源文件，仅拷贝
            shutil.copy2(file_path, destination_path)

        return {
            'path': destination_path,
            'filename': new_filename,
            'original_filename': original_filename,
            'size': file_size,
            'hash': file_hash
        }

    def get_file(self, entity_id, filename):
        entity_dir = self._get_entity_dir(entity_id)
        file_path = os.path.join(entity_dir, filename)
        if os.path.exists(file_path):
            return file_path
        return None

    def delete_file(self, entity_id, filename):
        entity_dir = self._get_entity_dir(entity_id)
        file_path = os.path.join(entity_dir, filename)
        if os.path.exists(file_path):
            os.remove(file_path)
            return True
        return False

    def move_to_recycle(self, entity_id, filename, original_filename=None):
        """把证据文件移入程序内回收站（可恢复），返回回收站中的完整路径

        仅在确认该文件不再被任何证据引用时调用（文件以内容哈希命名，可能被共用）。
        """
        return self._move_out(entity_id, filename, original_filename, settings.RECYCLE_BIN_DIR)

    def move_to_staging(self, entity_id, filename, original_filename=None, origin=None):
        """把证据文件移入暂存区并记录原证据关联信息（便于后续恢复），返回暂存区中的完整路径"""
        target = self._move_out(entity_id, filename, original_filename, settings.STAGING_DIR)
        if target:
            self._append_staging_record(target, original_filename or filename, origin)
        return target

    def list_staging_files(self):
        """暂存区文件列表（含原证据关联信息）

        已被手工移走的文件条目会自动从索引中清理；索引里没有的文件也一并列出。
        """
        records = self._read_staging_index()
        existing = [r for r in records
                    if r.get('staged_name')
                    and os.path.isfile(os.path.join(settings.STAGING_DIR, r['staged_name']))]
        if len(existing) != len(records):
            self._write_staging_index(existing)

        known = {r['staged_name'] for r in existing}
        if os.path.isdir(settings.STAGING_DIR):
            for name in sorted(os.listdir(settings.STAGING_DIR)):
                path = os.path.join(settings.STAGING_DIR, name)
                if name == self.STAGING_INDEX or name in known or not os.path.isfile(path):
                    continue
                existing.append({
                    'staged_name': name,
                    'original_filename': name,
                    'size': os.path.getsize(path),
                    'staged_at': datetime.fromtimestamp(
                        os.path.getmtime(path)).strftime('%Y-%m-%d %H:%M:%S'),
                })
        return existing

    def is_inside_storage(self, file_path):
        """文件是否已位于证据存储目录内（整棵 storage 目录，含其它库）"""
        storage_root = os.path.normcase(os.path.abspath(settings.STORAGE_DIR))
        target = os.path.normcase(os.path.abspath(file_path))
        return target == storage_root or target.startswith(storage_root + os.sep)

    def _append_staging_record(self, staged_path, original_filename, origin):
        records = self._read_staging_index()
        record = {
            'staged_name': os.path.basename(staged_path),
            'original_filename': original_filename,
            'size': os.path.getsize(staged_path),
            'staged_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        }
        record.update({k: v for k, v in (origin or {}).items() if v})
        records.append(record)
        self._write_staging_index(records)

    def _read_staging_index(self):
        path = os.path.join(settings.STAGING_DIR, self.STAGING_INDEX)
        if not os.path.exists(path):
            return []
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _write_staging_index(self, records):
        os.makedirs(settings.STAGING_DIR, exist_ok=True)
        with open(os.path.join(settings.STAGING_DIR, self.STAGING_INDEX), 'w',
                  encoding='utf-8') as f:
            json.dump(records, f, ensure_ascii=False, indent=2)

    def _move_out(self, entity_id, filename, original_filename, target_dir):
        """把证据目录中的文件移到回收站/暂存区，按「原文件名_时间戳」命名避免重名"""
        source = self.get_file(entity_id, filename)
        if not source:
            return None

        stem, ext = os.path.splitext(original_filename or filename)
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        os.makedirs(target_dir, exist_ok=True)
        target = self._unique_path(os.path.join(target_dir, f'{stem}_{stamp}{ext}'))
        shutil.move(source, target)
        return target

    def restore_file(self, entity_id, filename, moved_path):
        """把回收站/暂存区中的文件还原回证据目录（写库失败时回滚用）"""
        entity_dir = self._get_entity_dir(entity_id)
        if not os.path.exists(entity_dir):
            os.makedirs(entity_dir)
        shutil.move(moved_path, os.path.join(entity_dir, filename))

    def purge_file(self, path):
        """彻底删除文件（硬删除在写库成功后才执行，保证写库失败仍可还原）"""
        if path and os.path.exists(path):
            os.remove(path)

    def rollback_saved_file(self, saved_path, source_path, cut):
        """写库失败时回滚本次文件操作：复制删除副本，剪切把文件移回原位置"""
        if not saved_path or not os.path.exists(saved_path):
            return
        if cut:
            parent_dir = os.path.dirname(source_path)
            if parent_dir and not os.path.exists(parent_dir):
                os.makedirs(parent_dir)
            shutil.move(saved_path, source_path)
        else:
            os.remove(saved_path)

    @staticmethod
    def _unique_path(base_path):
        """避免路径冲突：若存在则追加 _2、_3 后缀"""
        if not os.path.exists(base_path):
            return base_path
        stem, ext = os.path.splitext(base_path)
        index = 2
        while os.path.exists('{}_{}{}'.format(stem, index, ext)):
            index += 1
        return '{}_{}{}'.format(stem, index, ext)

    def list_files(self, entity_id):
        entity_dir = self._get_entity_dir(entity_id)
        if not os.path.exists(entity_dir):
            return []
        
        files = []
        for filename in os.listdir(entity_dir):
            file_path = os.path.join(entity_dir, filename)
            if os.path.isfile(file_path):
                files.append({
                    'filename': filename,
                    'size': os.path.getsize(file_path),
                    'path': file_path
                })
        return files

    def delete_entity_files(self, entity_id):
        entity_dir = self._get_entity_dir(entity_id)
        if os.path.exists(entity_dir):
            shutil.rmtree(entity_dir)
            return True
        return False
