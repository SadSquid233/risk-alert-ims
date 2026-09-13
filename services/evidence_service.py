import os
from models.evidence import Evidence
from repositories.database_repo import DatabaseRepository
from repositories.file_storage_repo import FileStorageRepository
from services.entity_service import EntityService
from utils.logger import get_logger

logger = get_logger()


class EvidenceSaveError(Exception):
    """证据保存失败：本次文件操作已按需回滚，消息中附带回滚结果"""


class EvidenceService:
    def __init__(self):
        self.db_repo = DatabaseRepository()
        self.file_repo = FileStorageRepository()
        self.entity_service = EntityService()

    def create_evidence(self, entity_id, source, description, severity='moderate',
                        legal_score=None, moral_score=None,
                        tags=None, related_entity_id=None, file_path=None,
                        status='approved', cut=False):
        # individual 版无审核环节：上传证据默认直接审核通过（approved）
        evidence = Evidence(
            entity_id=entity_id,
            source=source,
            description=description,
            severity=severity,
            legal_score=legal_score,
            moral_score=moral_score,
            tags=tags or [],
            related_entity_id=related_entity_id,
            status=status
        )

        # 文件先落盘、再写库；任一步失败都要把文件回滚（剪切移回原位 / 复制删除副本）
        saved_file = None
        try:
            if file_path:
                saved_file = self.file_repo.save_file(
                    entity_id, file_path, os.path.basename(file_path), cut=cut)
                evidence.file_path = saved_file['filename']
                evidence.file_metadata = {
                    'original_filename': saved_file['original_filename'],
                    'size': saved_file['size'],
                    'hash': saved_file['hash']
                }

            self.db_repo.create_evidence(evidence)
        except Exception as e:
            note = self._rollback_file_write(entity_id, saved_file, file_path, cut, None)
            raise EvidenceSaveError(f'{e}{note}') from e

        self.entity_service.refresh_threat_level(entity_id)

        return evidence

    def get_evidence(self, evidence_id):
        return self.db_repo.get_evidence_by_id(evidence_id)

    def get_evidences_by_entity(self, entity_id):
        return self.db_repo.get_evidences_by_entity_id(entity_id)

    def update_evidence(self, evidence_id, remove_file=False, **kwargs):
        evidence = self.db_repo.get_evidence_by_id(evidence_id)
        if not evidence:
            return None, '证据不存在'

        if 'severity' in kwargs:
            evidence.severity = kwargs['severity']
        if 'legal_score' in kwargs:
            evidence.legal_score = kwargs['legal_score']
        if 'moral_score' in kwargs:
            evidence.moral_score = kwargs['moral_score']
        if 'source' in kwargs:
            evidence.source = kwargs['source']
        if 'tags' in kwargs:
            evidence.tags = kwargs['tags']
        if 'related_entity_id' in kwargs:
            evidence.related_entity_id = kwargs['related_entity_id']
        if 'description' in kwargs:
            evidence.description = kwargs['description']
        if 'status' in kwargs:
            evidence.status = kwargs['status']
        # 文件操作与写库同样要「全成功或全回滚」：先保存新文件，旧副本进回收站，最后写库
        cut = kwargs.get('cut', False)
        source_file = None
        saved_file = None
        retired_file = None
        try:
            if 'file_path' in kwargs:
                new_file_path = kwargs['file_path']
                if new_file_path:
                    source_file = new_file_path
                    saved_file = self.file_repo.save_file(
                        evidence.entity_id, new_file_path, os.path.basename(new_file_path),
                        cut=cut)
                    # 旧副本不再被任何证据引用时移入程序内回收站（可恢复），仍被引用则原地保留
                    if evidence.file_path and evidence.file_path != saved_file['filename']:
                        retired_file = self._retire_file(evidence)
                    evidence.file_path = saved_file['filename']
                    evidence.file_metadata = {
                        'original_filename': saved_file['original_filename'],
                        'size': saved_file['size'],
                        'hash': saved_file['hash']
                    }
                elif remove_file:
                    # 移除附件：只解除证据与文件的关联，磁盘上的证据文件保留
                    # （文件以内容哈希命名，可能被同实体下其它证据共用）
                    evidence.file_path = None
                    evidence.file_metadata = {}

            self.db_repo.update_evidence(evidence)
        except Exception as e:
            note = self._rollback_file_write(evidence.entity_id, saved_file, source_file, cut, retired_file)
            raise EvidenceSaveError(f'{e}{note}') from e

        if 'status' in kwargs:
            evidence.status = kwargs['status']

        self.entity_service.refresh_threat_level(evidence.entity_id)

        return evidence, '更新成功'

    def _retire_file(self, evidence):
        """把证据的旧副本移入程序内回收站，返回 (回收站路径, 原文件名)

        旧副本仍被其它证据（含待定区备份）引用时原地保留，返回 None。
        """
        if self.db_repo.count_file_references(evidence.entity_id, evidence.file_path, evidence.id) > 0:
            return None
        original_name = (evidence.file_metadata or {}).get('original_filename')
        recycle_path = self.file_repo.move_to_recycle(
            evidence.entity_id, evidence.file_path, original_name)
        if not recycle_path:
            return None
        return recycle_path, evidence.file_path

    def _rollback_file_write(self, entity_id, saved_file, source_file, cut, retired_file):
        """写库失败时回滚本次文件操作，返回追加到错误信息后的说明"""
        notes = []
        if retired_file:
            recycle_path, filename = retired_file
            try:
                self.file_repo.restore_from_recycle(entity_id, filename, recycle_path)
                notes.append('旧副本已从回收站还原')
            except Exception as e:
                logger.error('证据旧副本还原失败：%s', e)
                notes.append(f'旧副本需手动从回收站恢复：{recycle_path}')
        if saved_file:
            try:
                self.file_repo.rollback_saved_file(saved_file['path'], source_file, cut)
                notes.append('文件已移回原位置' if cut else '已删除本次复制的副本')
            except Exception as e:
                logger.error('证据文件回滚失败：%s', e)
                notes.append(f'文件回滚失败，需手动处理：{saved_file["path"]}')
        return f'（回滚结果：{"；".join(notes)}）' if notes else ''

    def delete_evidence(self, evidence_id):
        # 删除证据及其关联的附件文件
        evidence = self.db_repo.get_evidence_by_id(evidence_id)
        if not evidence:
            return False, '证据不存在'

        # 删除附件文件
        if evidence.file_path:
            self.file_repo.delete_file(evidence.entity_id, evidence.file_path)

        # 删除证据本身
        self.db_repo.delete_evidence(evidence_id)
        self.entity_service.refresh_threat_level(evidence.entity_id)

        return True, '删除成功'

    def approve_evidence(self, evidence_id):
        # 管理员审核通过证据
        # 法律/道德评分已由管理员直接设置，直接作为最终评分
        update_data = {'status': 'approved'}
        return self.update_evidence(evidence_id, **update_data)

    def reject_evidence(self, evidence_id, rejected_by):
        # 管理员驳回证据：将证据备份到待定区域，然后从正式表中删除
        evidence_row = self.db_repo.get_evidence_row(evidence_id)
        if not evidence_row:
            return False, '证据不存在'

        # 1. 将证据拷贝到待定区域
        self.db_repo.move_evidence_to_rejected(evidence_row, rejected_by)

        # 2. 从正式表中删除证据
        self.db_repo.delete_evidence(evidence_id)

        # 3. 刷新实体警示级别
        self.entity_service.refresh_threat_level(evidence_row['entity_id'])

        return True, '证据已驳回，数据已备份至待定区域'

    def get_all_rejected_evidences(self):
        # 获取所有被驳回的证据
        return self.db_repo.get_all_rejected_evidences()

    def get_all_duplicate_records(self):
        # 获取所有重复证据记录（数据库并入时发现，供后期人员处理）
        return self.db_repo.get_all_duplicates()

    def delete_duplicate_record(self, record_id):
        # 删除单条重复证据记录（后期人员处理完毕后清理）
        self.db_repo.delete_duplicate(record_id)

    def restore_rejected_evidence(self, evidence_id):
        # 从待定区域恢复证据
        return self.db_repo.restore_rejected_evidence(evidence_id)

    def delete_rejected_evidence(self, evidence_id):
        # 从待定区域永久删除证据
        self.db_repo.delete_rejected_evidence(evidence_id)
