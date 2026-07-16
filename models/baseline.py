import uuid
from datetime import datetime


class Baseline:
    def __init__(self, code, name, legal_description, moral_description, is_default=False, id=None, created_at=None):
        self.id = id or str(uuid.uuid4())
        self.code = code
        self.name = name
        self.legal_description = legal_description
        self.moral_description = moral_description
        self.is_default = is_default
        self.created_at = created_at or datetime.now().isoformat()

    def to_dict(self):
        return {
            'id': self.id,
            'code': self.code,
            'name': self.name,
            'legal_description': self.legal_description,
            'moral_description': self.moral_description,
            'is_default': self.is_default,
            'created_at': self.created_at
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=data.get('id'),
            code=data.get('code'),
            name=data.get('name'),
            legal_description=data.get('legal_description'),
            moral_description=data.get('moral_description'),
            is_default=data.get('is_default', False),
            created_at=data.get('created_at')
        )