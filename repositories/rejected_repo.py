from datetime import datetime
from repositories.base_repo import BaseRepository


class RejectedRepository(BaseRepository):
    """驳回待定区域数据库操作：管理被驳回证据的备份"""

    def move_evidence_to_rejected(self, evidence_row, rejected_by):
        """将证据数据移动到驳回待定区域"""
        rejected_at = datetime.now().isoformat()
        self._execute_update('''
            INSERT INTO rejected_evidences (
                id, entity_id, severity, legal_score, moral_score,
                source, tags, related_entity_id, file_path, file_metadata, description,
                status, baseline, collected_at, rejected_at, rejected_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            evidence_row['id'], evidence_row['entity_id'], evidence_row['severity'],
            evidence_row['legal_score'], evidence_row['moral_score'],
            evidence_row['source'], evidence_row['tags'], evidence_row['related_entity_id'],
            evidence_row['file_path'], evidence_row['file_metadata'], evidence_row['description'],
            evidence_row['status'], evidence_row['baseline'], evidence_row['collected_at'],
            rejected_at, rejected_by
        ))

    def get_all_rejected_evidences(self):
        """获取所有被驳回的证据"""
        rows = self._execute_query(
            'SELECT * FROM rejected_evidences ORDER BY rejected_at DESC',
            fetch_all=True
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
                id, entity_id, severity, legal_score, moral_score,
                source, tags, related_entity_id, file_path, file_metadata, description,
                status, baseline, collected_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            evidence['id'], evidence['entity_id'], evidence['severity'],
            evidence['legal_score'], evidence['moral_score'],
            evidence['source'], evidence['tags'], evidence['related_entity_id'],
            evidence['file_path'], evidence['file_metadata'], evidence['description'],
            evidence['status'], evidence['baseline'], evidence['collected_at']
        ))
        # 清理待定区域
        self._execute_update('DELETE FROM rejected_evidences WHERE id = ?', (evidence_id,))
        return True

    def delete_rejected_evidence(self, evidence_id):
        """从待定区域永久删除证据备份"""
        self._execute_update('DELETE FROM rejected_evidences WHERE id = ?', (evidence_id,))
