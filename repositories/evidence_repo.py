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

    def count_file_references(self, entity_id, filename, exclude_evidence_id):
        """统计同一实体下仍引用该证据文件的其它记录数（含待定区备份）

        证据文件以内容哈希命名，同一实体的多条证据可能指向同一个文件，
        因此删除/移走文件前必须确认没有别的记录还在用它。
        """
        row = self._execute_query('''
            SELECT (SELECT COUNT(*) FROM evidences
                    WHERE entity_id = ? AND file_path = ? AND id <> ?)
                 + (SELECT COUNT(*) FROM rejected_evidences
                    WHERE entity_id = ? AND file_path = ?) AS total
        ''', (entity_id, filename, exclude_evidence_id, entity_id, filename))
        return int(row['total']) if row else 0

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
