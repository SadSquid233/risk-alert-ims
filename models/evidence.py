import uuid
from datetime import datetime

from config.settings import SEVERITY_WEIGHTS


class Evidence:
    def __init__(self, entity_id, source, description=None, severity='moderate', legal_score=None, moral_score=None,
                 tags=None, related_entity_id=None, file_path=None, file_metadata=None,
                 status='pending', id=None, collected_at=None):
        self.id = id or str(uuid.uuid4())
        self.entity_id = entity_id
        self.severity = severity
        self.legal_score = legal_score
        self.moral_score = moral_score
        self.source = source
        self.tags = tags or []
        self.related_entity_id = related_entity_id
        self.file_path = file_path
        self.file_metadata = file_metadata or {}
        self.description = description
        self.status = status
        self.collected_at = collected_at or datetime.now().isoformat()

    def calculate_comprehensive_score(self):
        # 综合评分 = (法律评分 + 道德评分) / 2 × 严重程度权重
        # 未录入法律/道德评分时评分为 0
        scores = [s for s in (self.legal_score, self.moral_score) if s is not None]
        if not scores:
            return 0
        base = sum(scores) / len(scores)
        return base * SEVERITY_WEIGHTS.get(self.severity, 1.0)

    def to_dict(self):
        return {
            'id': self.id,
            'entity_id': self.entity_id,
            'severity': self.severity,
            'legal_score': self.legal_score,
            'moral_score': self.moral_score,
            'source': self.source,
            'tags': self.tags,
            'related_entity_id': self.related_entity_id,
            'file_path': self.file_path,
            'file_metadata': self.file_metadata,
            'description': self.description,
            'status': self.status,
            'collected_at': self.collected_at
        }

    @classmethod
    def from_dict(cls, data):
        import json
        tags = data.get('tags', [])
        if isinstance(tags, str):
            tags = json.loads(tags)
        file_metadata = data.get('file_metadata', {})
        if isinstance(file_metadata, str):
            file_metadata = json.loads(file_metadata)
        return cls(
            id=data.get('id'),
            entity_id=data.get('entity_id'),
            severity=data.get('severity', 'moderate'),
            legal_score=data.get('legal_score'),
            moral_score=data.get('moral_score'),
            source=data.get('source'),
            tags=tags,
            related_entity_id=data.get('related_entity_id'),
            file_path=data.get('file_path'),
            file_metadata=file_metadata,
            description=data.get('description'),
            status=data.get('status', 'pending'),
            collected_at=data.get('collected_at')
        )
