from models.review import Review
from repositories.database_repo import DatabaseRepository


class ReviewService:
    """评审服务层，处理编辑员提交评审和管理员查看评审的业务逻辑"""

    def __init__(self):
        self.db_repo = DatabaseRepository()

    def submit_review(self, evidence_id, reviewer_id, reviewer_name, legal_score, moral_score, comment=''):
        # 编辑员提交评审：法律评分 + 道德评分 + 评审意见
        # 同一评审人对同一证据只能提交一次评审
        if legal_score is not None and (legal_score < 1 or legal_score > 10):
            return None, '法律评分必须在1-10之间'
        if moral_score < 1 or moral_score > 10:
            return None, '道德评分必须在1-10之间'

        # 检查是否已评审过
        existing = self.db_repo.get_review_by_reviewer(evidence_id, reviewer_id)
        if existing:
            return None, '您已经对该证据提交过评审'

        review = Review(
            evidence_id=evidence_id,
            reviewer_id=reviewer_id,
            reviewer_name=reviewer_name,
            legal_score=legal_score,
            moral_score=moral_score,
            comment=comment
        )
        self.db_repo.create_review(review)
        return review, '评审提交成功'

    def get_reviews_by_evidence(self, evidence_id):
        # 获取某证据的所有评审记录
        return self.db_repo.get_reviews_by_evidence(evidence_id)

    def _calculate_score(self, scores):
        # 通用评分计算规则：评审人数<=3时直接求均分；>3时去掉一个最高分和一个最低分再求均分
        if not scores:
            return None
        if len(scores) <= 3:
            avg_score = sum(scores) / len(scores)
        else:
            sorted_scores = sorted(scores)
            trimmed_scores = sorted_scores[1:-1]
            avg_score = sum(trimmed_scores) / len(trimmed_scores)
        return round(avg_score, 2)

    def calculate_legal_score(self, evidence_id):
        # 计算证据的最终法律评分
        reviews = self.db_repo.get_reviews_by_evidence(evidence_id)
        if not reviews:
            return None, 0
        scores = [r.legal_score for r in reviews if r.legal_score is not None]
        return self._calculate_score(scores), len(scores)

    def calculate_moral_score(self, evidence_id):
        # 计算证据的最终道德评分
        reviews = self.db_repo.get_reviews_by_evidence(evidence_id)
        if not reviews:
            return None, 0
        scores = [r.moral_score for r in reviews]
        return self._calculate_score(scores), len(scores)

    def has_reviewed(self, evidence_id, reviewer_id):
        # 检查某评审人是否已对某证据提交过评审
        return self.db_repo.get_review_by_reviewer(evidence_id, reviewer_id) is not None
