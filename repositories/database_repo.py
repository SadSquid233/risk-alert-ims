from repositories.entity_repo import EntityRepository
from repositories.evidence_repo import EvidenceRepository
from repositories.user_repo import UserRepository
from repositories.baseline_repo import BaselineRepository
from repositories.rejected_repo import RejectedRepository


class DatabaseRepository(
    EntityRepository,
    EvidenceRepository,
    UserRepository,
    BaselineRepository,
    RejectedRepository
):
    """数据库统一入口，组合所有子 Repository 的职责"""
    pass
