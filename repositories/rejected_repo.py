from datetime import datetime
from repositories.base_repo import BaseRepository


class RejectedRepository(BaseRepository):
    """驳回待定区域数据库操作：管理被驳回证据及其评审记录的备份"""

    def move_evidence_to_rejected(self, evidence_row, rejected_by):
        """将证据数据移动到驳回待定区域"""
        rejected_at = datetime.now().isoformat()
        self._execute_update('''
            INSERT INTO rejected_evidences (
                id, entity_id, severity, legal_score, moral_score, reviewer_scores,
                source, tags, related_entity_id, file_path, file_metadata, description,
                status, baseline, collected_at, rejected_at, rejected_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            evidence_row['id'], evidence_row['entity_id'], evidence_row['severity'],
            evidence_row['legal_score'], evidence_row['moral_score'], evidence_row['reviewer_scores'],
            evidence_row['source'], evidence_row['tags'], evidence_row['related_entity_id'],
            evidence_row['file_path'], evidence_row['file_metadata'], evidence_row['description'],
            evidence_row['status'], evidence_row['baseline'], evidence_row['collected_at'],
            rejected_at, rejected_by
        ))

    def move_reviews_to_rejected(self, evidence_id):
        """将某证据的所有评审记录移动到驳回待定区域"""
        self._execute_update('''
            INSERT INTO rejected_reviews (id, evidence_id, reviewer_id, reviewer_name, moral_score, comment, created_at)
            SELECT id, evidence_id, reviewer_id, reviewer_name, moral_score, comment, created_at
            FROM reviews WHERE evidence_id = ?
        ''', (evidence_id,))

    def get_all_rejected_evidences(self):
        """获取所有被驳回的证据"""
        rows = self._execute_query(
            'SELECT * FROM rejected_evidences ORDER BY rejected_at DESC',
            fetch_all=True
        )
        return [dict(row) for row in rows]

    def get_rejected_reviews(self, evidence_id):
        """获取某个被驳回证据的评审记录"""
        rows = self._execute_query(
            'SELECT * FROM rejected_reviews WHERE evidence_id = ? ORDER BY created_at',
            (evidence_id,), fetch_all=True
        )
        return [dict(row) for row in rows]

    def restore_rejected_evidence(self, evidence_id):
        """从待定区域恢复证据到正式表"""
        row = self._execute_query('SELECT * FROM rejected_evidences WHERE id = ?', (evidence_id,))
        if not row:
            return False
        evidence = dict(row)
        self._execute_update('''
            INSERT INTO evidences (
                id, entity_id, severity, legal_score, moral_score, reviewer_scores,
                source, tags, related_entity_id, file_path, file_metadata, description,
                status, baseline, collected_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            evidence['id'], evidence['entity_id'], evidence['severity'],
            evidence['legal_score'], evidence['moral_score'], evidence['reviewer_scores'],
            evidence['source'], evidence['tags'], evidence['related_entity_id'],
            evidence['file_path'], evidence['file_metadata'], evidence['description'],
            evidence['status'], evidence['baseline'], evidence['collected_at']
        ))
        # 恢复关联的评审记录
        self._execute_update('''
            INSERT INTO reviews (id, evidence_id, reviewer_id, reviewer_name, moral_score, comment, created_at)
            SELECT id, evidence_id, reviewer_id, reviewer_name, moral_score, comment, created_at
            FROM rejected_reviews WHERE evidence_id = ?
        ''', (evidence_id,))
        # 清理待定区域
        self._execute_update('DELETE FROM rejected_reviews WHERE evidence_id = ?', (evidence_id,))
        self._execute_update('DELETE FROM rejected_evidences WHERE id = ?', (evidence_id,))
        return True

    def delete_rejected_evidence(self, evidence_id):
        """从待定区域永久删除证据及评审记录"""
        self._execute_update('DELETE FROM rejected_reviews WHERE evidence_id = ?', (evidence_id,))
        self._execute_update('DELETE FROM rejected_evidences WHERE id = ?', (evidence_id,))
