import json
from models.evidence import Evidence
from repositories.base_repo import BaseRepository


class EvidenceRepository(BaseRepository):
    """Evidence（证据）数据库操作"""

    def get_evidences_by_entity_id(self, entity_id):
        rows = self._execute_query(
            'SELECT * FROM evidences WHERE entity_id = ? ORDER BY collected_at DESC',
            (entity_id,), fetch_all=True
        )
        return [Evidence.from_dict(dict(row)) for row in rows]

    def get_evidence_by_id(self, evidence_id):
        row = self._execute_query('SELECT * FROM evidences WHERE id = ?', (evidence_id,))
        if row:
            return Evidence.from_dict(dict(row))
        return None

    def get_pending_evidences(self):
        # 获取所有待评审（待审核）的证据
        rows = self._execute_query(
            'SELECT * FROM evidences WHERE status = ? ORDER BY collected_at DESC',
            ('pending',), fetch_all=True
        )
        return [Evidence.from_dict(dict(row)) for row in rows]

    def get_evidence_row(self, evidence_id):
        """获取证据原始行数据（dict形式），用于驳回时移动数据"""
        row = self._execute_query('SELECT * FROM evidences WHERE id = ?', (evidence_id,))
        if row:
            return dict(row)
        return None

    def create_evidence(self, evidence):
        self._execute_update('''
            INSERT INTO evidences (id, entity_id, severity, legal_score, moral_score, reviewer_scores,
                                   source, tags, related_entity_id, file_path, file_metadata, description,
                                   status, baseline, collected_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            evidence.id, evidence.entity_id, evidence.severity,
            evidence.legal_score, evidence.moral_score,
            json.dumps(evidence.reviewer_scores), evidence.source,
            json.dumps(evidence.tags), evidence.related_entity_id,
            evidence.file_path, json.dumps(evidence.file_metadata),
            evidence.description, evidence.status, evidence.baseline,
            evidence.collected_at
        ))

    def update_evidence(self, evidence):
        self._execute_update('''
            UPDATE evidences 
            SET severity=?, legal_score=?, moral_score=?, reviewer_scores=?, source=?, tags=?,
                related_entity_id=?, file_path=?, file_metadata=?, description=?, status=?, baseline=?
            WHERE id=?
        ''', (
            evidence.severity, evidence.legal_score, evidence.moral_score,
            json.dumps(evidence.reviewer_scores), evidence.source,
            json.dumps(evidence.tags), evidence.related_entity_id,
            evidence.file_path, json.dumps(evidence.file_metadata),
            evidence.description, evidence.status, evidence.baseline,
            evidence.id
        ))

    def delete_evidence(self, evidence_id):
        self._execute_update('DELETE FROM evidences WHERE id = ?', (evidence_id,))
