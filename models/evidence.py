import uuid
from datetime import datetime


class Evidence:
    def __init__(self, entity_id, source, description=None, severity='moderate', legal_score=None, moral_score=None,
                 reviewer_scores=None, tags=None, related_entity_id=None, file_path=None, file_metadata=None,
                 status='pending', baseline='china', id=None, collected_at=None):
        self.id = id or str(uuid.uuid4())
        self.entity_id = entity_id
        self.severity = severity
        self.legal_score = legal_score
        self.moral_score = moral_score
        self.reviewer_scores = reviewer_scores or []
        self.source = source
        self.tags = tags or []
        self.related_entity_id = related_entity_id
        self.file_path = file_path
        self.file_metadata = file_metadata or {}
        self.description = description
        self.status = status
        self.baseline = baseline
        self.collected_at = collected_at or datetime.now().isoformat()

    def calculate_comprehensive_score(self):
        scores = []
        if self.legal_score is not None:
            scores.append(self.legal_score * 0.3)
        if self.moral_score is not None:
            scores.append(self.moral_score * 0.2)
        if self.reviewer_scores:
            valid_scores = sorted(self.reviewer_scores)[1:-1] if len(self.reviewer_scores) > 2 else self.reviewer_scores
            avg_reviewer = sum(valid_scores) / len(valid_scores)
            scores.append(avg_reviewer * 0.5)
        return sum(scores) if scores else 0

    def to_dict(self):
        return {
            'id': self.id,
            'entity_id': self.entity_id,
            'severity': self.severity,
            'legal_score': self.legal_score,
            'moral_score': self.moral_score,
            'reviewer_scores': self.reviewer_scores,
            'source': self.source,
            'tags': self.tags,
            'related_entity_id': self.related_entity_id,
            'file_path': self.file_path,
            'file_metadata': self.file_metadata,
            'description': self.description,
            'status': self.status,
            'baseline': self.baseline,
            'collected_at': self.collected_at
        }

    @classmethod
    def from_dict(cls, data):
        import json
        reviewer_scores = data.get('reviewer_scores', [])
        if isinstance(reviewer_scores, str):
            reviewer_scores = json.loads(reviewer_scores)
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
            reviewer_scores=reviewer_scores,
            source=data.get('source'),
            tags=tags,
            related_entity_id=data.get('related_entity_id'),
            file_path=data.get('file_path'),
            file_metadata=file_metadata,
            description=data.get('description'),
            status=data.get('status', 'pending'),
            baseline=data.get('baseline', 'china'),
            collected_at=data.get('collected_at')
        )
