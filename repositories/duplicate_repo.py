"""重复证据记录（duplicate_evidences）数据库操作

记录数据库并入时发现的重复证据，供后期人员处理（查看/删除）。
"""
from repositories.base_repo import BaseRepository


class DuplicateRepository(BaseRepository):
    """重复证据记录数据库操作"""

    def get_all_duplicates(self):
        """获取所有重复证据记录，按合并时间倒序"""
        rows = self._execute_query(
            'SELECT * FROM duplicate_evidences ORDER BY merged_at DESC',
            fetch_all=True
        )
        return [dict(row) for row in rows]

    def delete_duplicate(self, record_id):
        """删除单条重复证据记录（后期人员处理完毕后清理）"""
        self._execute_update('DELETE FROM duplicate_evidences WHERE id = ?', (record_id,))
