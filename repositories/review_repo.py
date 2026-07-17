from models.review import Review
from repositories.base_repo import BaseRepository


class ReviewRepository(BaseRepository):
    """Review（证据评审记录）数据库操作"""

    def create_review(self, review):
        self._execute_update('''
            INSERT INTO reviews (id, evidence_id, reviewer_id, reviewer_name, legal_score, moral_score, comment, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            review.id, review.evidence_id, review.reviewer_id,
            review.reviewer_name, review.legal_score, review.moral_score,
            review.comment, review.created_at
        ))

    def get_reviews_by_evidence(self, evidence_id):
        rows = self._execute_query(
            'SELECT * FROM reviews WHERE evidence_id = ? ORDER BY created_at',
            (evidence_id,), fetch_all=True
        )
        return [Review.from_dict(dict(row)) for row in rows]

    def get_review_by_reviewer(self, evidence_id, reviewer_id):
        row = self._execute_query(
            'SELECT * FROM reviews WHERE evidence_id = ? AND reviewer_id = ?',
            (evidence_id, reviewer_id)
        )
        if row:
            return Review.from_dict(dict(row))
        return None

    def delete_reviews_by_evidence(self, evidence_id):
        self._execute_update('DELETE FROM reviews WHERE evidence_id = ?', (evidence_id,))
