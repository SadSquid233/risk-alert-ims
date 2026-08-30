import os
import shutil
import hashlib
from config.active_db import get_active_storage_path
from config.settings import MAX_FILE_SIZE


class FileStorageRepository:
    """证据文件存储：绑定当前活动数据库对应的证据目录（每库独立）"""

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