from models.baseline import Baseline
from repositories.base_repo import BaseRepository


class BaselineRepository(BaseRepository):
    """Baseline（法律/道德基准）数据库操作"""

    def get_all_baselines(self):
        rows = self._execute_query('SELECT * FROM baselines ORDER BY is_default DESC, name', fetch_all=True)
        return [Baseline.from_dict(dict(row)) for row in rows]

    def get_baseline_by_code(self, code):
        row = self._execute_query('SELECT * FROM baselines WHERE code = ?', (code,))
        if row:
            return Baseline.from_dict(dict(row))
        return None

    def create_baseline(self, baseline):
        self._execute_update('''
            INSERT INTO baselines (id, code, name, legal_description, moral_description, is_default, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            baseline.id, baseline.code, baseline.name,
            baseline.legal_description, baseline.moral_description,
            1 if baseline.is_default else 0, baseline.created_at
        ))

    def update_baseline(self, baseline):
        self._execute_update('''
            UPDATE baselines SET name=?, legal_description=?, moral_description=?, is_default=? WHERE code=?
        ''', (
            baseline.name, baseline.legal_description, baseline.moral_description,
            1 if baseline.is_default else 0, baseline.code
        ))
