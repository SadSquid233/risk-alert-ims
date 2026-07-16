from models.user import User
from repositories.base_repo import BaseRepository


class UserRepository(BaseRepository):
    """User（用户）数据库操作"""

    def get_user_by_username(self, username):
        row = self._execute_query('SELECT * FROM users WHERE username = ?', (username,))
        if row:
            return User.from_dict(dict(row))
        return None

    def get_user_by_id(self, user_id):
        row = self._execute_query('SELECT * FROM users WHERE id = ?', (user_id,))
        if row:
            return User.from_dict(dict(row))
        return None

    def get_all_users(self):
        rows = self._execute_query('SELECT * FROM users ORDER BY created_at DESC', fetch_all=True)
        return [User.from_dict(dict(row)) for row in rows]

    def create_user(self, user):
        self._execute_update('''
            INSERT INTO users (id, username, password_hash, role, created_at)
            VALUES (?, ?, ?, ?, ?)
        ''', (user.id, user.username, user.password_hash, user.role, user.created_at))

    def update_user(self, user):
        self._execute_update('''
            UPDATE users SET username=?, password_hash=?, role=?, last_login=? WHERE id=?
        ''', (user.username, user.password_hash, user.role, user.last_login, user.id))

    def delete_user(self, user_id):
        self._execute_update('DELETE FROM users WHERE id = ?', (user_id,))
