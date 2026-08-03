import os
from models.evidence import Evidence
from repositories.database_repo import DatabaseRepository
from repositories.file_storage_repo import FileStorageRepository
from services.entity_service import EntityService
from services.review_service import ReviewService


class EvidenceService:
    def __init__(self):
        self.db_repo = DatabaseRepository()
        self.file_repo = FileStorageRepository()
        self.entity_service = EntityService()
        self.review_service = ReviewService()

    def create_evidence(self, entity_id, source, description, severity='moderate',
                        legal_score=None, moral_score=None, reviewer_scores=None,
                        tags=None, related_entity_id=None, file_path=None,
                        status='pending', baseline='china'):
        evidence = Evidence(
            entity_id=entity_id,
            source=source,
            description=description,
            severity=severity,
            legal_score=legal_score,
            moral_score=moral_score,
            reviewer_scores=reviewer_scores or [],
            tags=tags or [],
            related_entity_id=related_entity_id,
            status=status,
            baseline=baseline
        )

        if file_path:
            file_metadata = self.file_repo.save_file(entity_id, file_path, os.path.basename(file_path))
            evidence.file_path = file_metadata['filename']
            evidence.file_metadata = {
                'original_filename': file_metadata['original_filename'],
                'size': file_metadata['size'],
                'hash': file_metadata['hash']
            }

        self.db_repo.create_evidence(evidence)
        self.entity_service.refresh_threat_level(entity_id)

        return evidence

    def get_evidence(self, evidence_id):
        return self.db_repo.get_evidence_by_id(evidence_id)

    def get_evidences_by_entity(self, entity_id):
        return self.db_repo.get_evidences_by_entity_id(entity_id)

    def get_pending_evidences(self):
        # 获取所有待评审（待审核）的证据
        return self.db_repo.get_pending_evidences()

    def update_evidence(self, evidence_id, **kwargs):
        evidence = self.db_repo.get_evidence_by_id(evidence_id)
        if not evidence:
            return None, '证据不存在'

        if 'severity' in kwargs:
            evidence.severity = kwargs['severity']
        if 'legal_score' in kwargs:
            evidence.legal_score = kwargs['legal_score']
        if 'moral_score' in kwargs:
            evidence.moral_score = kwargs['moral_score']
        if 'reviewer_scores' in kwargs:
            evidence.reviewer_scores = kwargs['reviewer_scores']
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
        if 'baseline' in kwargs:
            evidence.baseline = kwargs['baseline']
        if 'file_path' in kwargs:
            new_file_path = kwargs['file_path']
            if new_file_path:
                # 删除旧文件
                if evidence.file_path:
                    self.file_repo.delete_file(evidence.entity_id, evidence.file_path)
                # 保存新文件
                file_metadata = self.file_repo.save_file(evidence.entity_id, new_file_path, os.path.basename(new_file_path))
                evidence.file_path = file_metadata['filename']
                evidence.file_metadata = {
                    'original_filename': file_metadata['original_filename'],
                    'size': file_metadata['size'],
                    'hash': file_metadata['hash']
                }

        if 'status' not in kwargs:
            # 未显式指定状态时，编辑后重置为待审核
            evidence.status = 'pending'

        self.db_repo.update_evidence(evidence)
        self.entity_service.refresh_threat_level(evidence.entity_id)

        return evidence, '更新成功'

    def delete_evidence(self, evidence_id):
        # 删除证据及其关联的文件和评审记录
        evidence = self.db_repo.get_evidence_by_id(evidence_id)
        if not evidence:
            return False, '证据不存在'

        # 删除附件文件
        if evidence.file_path:
            self.file_repo.delete_file(evidence.entity_id, evidence.file_path)

        # 删除该证据的所有评审记录
        self.db_repo.delete_reviews_by_evidence(evidence_id)
        # 删除证据本身
        self.db_repo.delete_evidence(evidence_id)
        self.entity_service.refresh_threat_level(evidence.entity_id)

        return True, '删除成功'

    def approve_evidence(self, evidence_id):
        # 管理员审核通过证据
        # 审核通过时自动根据评审记录计算最终法律评分和道德评分
        legal_score, _ = self.review_service.calculate_legal_score(evidence_id)
        moral_score, _ = self.review_service.calculate_moral_score(evidence_id)

        update_data = {'status': 'approved'}
        if legal_score is not None:
            update_data['legal_score'] = legal_score
        if moral_score is not None:
            update_data['moral_score'] = moral_score

        return self.update_evidence(evidence_id, **update_data)

    def reject_evidence(self, evidence_id, rejected_by):
        # 管理员驳回证据：将证据及其评审记录移动到待定备份区域，然后从正式表中删除
        evidence_row = self.db_repo.get_evidence_row(evidence_id)
        if not evidence_row:
            return False, '证据不存在'

        # 1. 将证据和评审记录拷贝到待定区域
        self.db_repo.move_evidence_to_rejected(evidence_row, rejected_by)
        self.db_repo.move_reviews_to_rejected(evidence_id)

        # 2. 从正式表中删除证据和评审记录
        self.db_repo.delete_reviews_by_evidence(evidence_id)
        self.db_repo.delete_evidence(evidence_id)

        # 3. 刷新对象警示级别
        self.entity_service.refresh_threat_level(evidence_row['entity_id'])

        return True, '证据已驳回，数据已备份至待定区域'

    def get_all_rejected_evidences(self):
        # 获取所有被驳回的证据
        return self.db_repo.get_all_rejected_evidences()

    def restore_rejected_evidence(self, evidence_id):
        # 从待定区域恢复证据
        return self.db_repo.restore_rejected_evidence(evidence_id)

    def delete_rejected_evidence(self, evidence_id):
        # 从待定区域永久删除证据
        self.db_repo.delete_rejected_evidence(evidence_id)

    def archive_evidence(self, evidence_id):
        return self.update_evidence(evidence_id, status='archived')

    def add_reviewer_score(self, evidence_id, score):
        evidence = self.db_repo.get_evidence_by_id(evidence_id)
        if not evidence:
            return None, '证据不存在'

        if score < 1 or score > 10:
            return None, '评分必须在1-10之间'

        evidence.reviewer_scores.append(score)
        self.db_repo.update_evidence(evidence)
        self.entity_service.refresh_threat_level(evidence.entity_id)

        return evidence, '评分已添加'
