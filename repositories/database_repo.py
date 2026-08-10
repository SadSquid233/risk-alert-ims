from repositories.entity_repo import EntityRepository
from repositories.evidence_repo import EvidenceRepository
from repositories.user_repo import UserRepository
from repositories.rejected_repo import RejectedRepository
from repositories.duplicate_repo import DuplicateRepository


class DatabaseRepository(
    EntityRepository,
    EvidenceRepository,
    UserRepository,
    RejectedRepository,
    DuplicateRepository
):
    """数据库统一入口，组合所有子 Repository 的职责"""
    pass
