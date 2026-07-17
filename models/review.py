import uuid
from datetime import datetime


class Review:
    """证据评审记录模型，存储编辑员对证据的法律评分、道德评分和评审意见"""

    def __init__(self, evidence_id, reviewer_id, reviewer_name, legal_score, moral_score, comment, id=None, created_at=None):
        self.id = id or str(uuid.uuid4())
        self.evidence_id = evidence_id          # 关联的证据ID
        self.reviewer_id = reviewer_id          # 评审人用户ID
        self.reviewer_name = reviewer_name      # 评审人用户名（冗余存储，方便查询展示）
        self.legal_score = legal_score          # 法律评分（1-10分）
        self.moral_score = moral_score          # 道德评分（1-10分）
        self.comment = comment                  # 评审意见
        self.created_at = created_at or datetime.now().isoformat()

    def to_dict(self):
        return {
            'id': self.id,
            'evidence_id': self.evidence_id,
            'reviewer_id': self.reviewer_id,
            'reviewer_name': self.reviewer_name,
            'legal_score': self.legal_score,
            'moral_score': self.moral_score,
            'comment': self.comment,
            'created_at': self.created_at
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=data.get('id'),
            evidence_id=data.get('evidence_id'),
            reviewer_id=data.get('reviewer_id'),
            reviewer_name=data.get('reviewer_name'),
            legal_score=data.get('legal_score'),
            moral_score=data.get('moral_score'),
            comment=data.get('comment'),
            created_at=data.get('created_at')
        )
