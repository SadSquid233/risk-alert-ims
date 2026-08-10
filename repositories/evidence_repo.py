import json
from models.evidence import Evidence
from repositories.base_repo import BaseRepository


class EvidenceRepository(BaseRepository):
    """Evidence（证据）数据库操作"""

    def get_evidences_by_entity_id(self, entity_id, status=None):
        # status 为 None 时返回该实体的全部证据（UI 展示用）
        query = 'SELECT * FROM evidences WHERE entity_id = ?'
        params = [entity_id]
        if status:
            query += ' AND status = ?'
            params.append(status)
        query += ' ORDER BY collected_at DESC'
        rows = self._execute_query(query, params, fetch_all=True)
        return [Evidence.from_dict(dict(row)) for row in rows]

    def get_evidence_by_id(self, evidence_id):
        row = self._execute_query('SELECT * FROM evidences WHERE id = ?', (evidence_id,))
        if row:
            return Evidence.from_dict(dict(row))
        return None

    def get_evidence_row(self, evidence_id):
        """获取证据原始行数据（dict形式），用于驳回时移动数据"""
        row = self._execute_query('SELECT * FROM evidences WHERE id = ?', (evidence_id,))
        if row:
            return dict(row)
        return None

    def create_evidence(self, evidence):
        self._execute_update('''
            INSERT INTO evidences (id, entity_id, severity, legal_score, moral_score,
                                   source, tags, related_entity_id, file_path, file_metadata, description,
                                   status, collected_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            evidence.id, evidence.entity_id, evidence.severity,
            evidence.legal_score, evidence.moral_score, evidence.source,
            json.dumps(evidence.tags), evidence.related_entity_id,
            evidence.file_path, json.dumps(evidence.file_metadata),
            evidence.description, evidence.status,
            evidence.collected_at
        ))

    def update_evidence(self, evidence):
        self._execute_update('''
            UPDATE evidences 
            SET severity=?, legal_score=?, moral_score=?, source=?, tags=?,
                related_entity_id=?, file_path=?, file_metadata=?, description=?, status=?
            WHERE id=?
        ''', (
            evidence.severity, evidence.legal_score, evidence.moral_score, evidence.source,
            json.dumps(evidence.tags), evidence.related_entity_id,
            evidence.file_path, json.dumps(evidence.file_metadata),
            evidence.description, evidence.status,
            evidence.id
        ))

    def delete_evidence(self, evidence_id):
        self._execute_update('DELETE FROM evidences WHERE id = ?', (evidence_id,))
