import uuid
from datetime import datetime


class Entity:
    def __init__(self, nickname, entity_type, scope, real_name=None, description=None, threat_level='unrated',
                 scope_detail=None, id=None, created_at=None, updated_at=None):
        self.id = id or str(uuid.uuid4())
        self.nickname = nickname
        self.real_name = real_name
        self.entity_type = entity_type
        self.scope = scope
        self.scope_detail = scope_detail
        self.description = description
        self.threat_level = threat_level
        self.created_at = created_at or datetime.now().isoformat()
        self.updated_at = updated_at or datetime.now().isoformat()

    def to_dict(self):
        return {
            'id': self.id,
            'nickname': self.nickname,
            'real_name': self.real_name,
            'entity_type': self.entity_type,
            'scope': self.scope,
            'scope_detail': self.scope_detail,
            'description': self.description,
            'threat_level': self.threat_level,
            'created_at': self.created_at,
            'updated_at': self.updated_at
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=data.get('id'),
            nickname=data.get('nickname'),
            real_name=data.get('real_name'),
            entity_type=data.get('entity_type'),
            scope=data.get('scope'),
            scope_detail=data.get('scope_detail'),
            description=data.get('description'),
            threat_level=data.get('threat_level', 'unrated'),
            created_at=data.get('created_at'),
            updated_at=data.get('updated_at')
        )
