import hashlib
from datetime import datetime
from repositories.database_repo import DatabaseRepository


class AuthService:
    def __init__(self):
        self.db_repo = DatabaseRepository()

    def _hash_password(self, password):
        return hashlib.sha256(password.encode()).hexdigest()

    def login(self, username, password):
        user = self.db_repo.get_user_by_username(username)
        if not user:
            return None, '用户不存在'
        
        password_hash = self._hash_password(password)
        if user.password_hash != password_hash:
            return None, '密码错误'
        
        user.last_login = datetime.now().isoformat()
        self.db_repo.update_user(user)
        
        return user, '登录成功'

    def register(self, username, password, role='viewer'):
        if self.db_repo.get_user_by_username(username):
            return False, '用户名已存在'
        
        from models.user import User
        password_hash = self._hash_password(password)
        user = User(username=username, password_hash=password_hash, role=role)
        self.db_repo.create_user(user)
        
        return True, '注册成功'

    def change_password(self, user_id, old_password, new_password):
        user = self.db_repo.get_user_by_id(user_id)
        if not user:
            return False, '用户不存在'
        
        if user.password_hash != self._hash_password(old_password):
            return False, '旧密码错误'
        
        user.password_hash = self._hash_password(new_password)
        self.db_repo.update_user(user)
        
        return True, '密码修改成功'

    def get_user_permissions(self, role):
        permissions = {
            'admin': {
                'create_entity': True,
                'edit_entity': True,
                'delete_entity': True,
                'create_evidence': True,
                'edit_evidence': True,
                'delete_evidence': True,
                'approve_evidence': True,
                'submit_review': False,       # 管理员不需要提交评审，直接审核
                'view_reviews': True,         # 管理员可以查看所有评审
                'view_entities': True,
                'view_evidences': True,
                'export_report': True,
                'manage_users': True,
                'manage_baselines': True
            },
            'editor': {
                'create_entity': True,
                'edit_entity': True,
                'delete_entity': False,
                'create_evidence': True,
                'edit_evidence': True,
                'delete_evidence': False,
                'approve_evidence': False,  # 编辑员不能直接审核通过，只能提交评审
                'submit_review': True,      # 编辑员可以提交评审
                'view_reviews': False,      # 编辑员不能查看其他人的评审
                'view_entities': True,
                'view_evidences': True,
                'export_report': True,
                'manage_users': False,
                'manage_baselines': False
            },
            'viewer': {
                'create_entity': True,       # 查看员可新建风险对象
                'edit_entity': False,
                'delete_entity': False,
                'create_evidence': True,     # 查看员可录入证据
                'edit_evidence': False,
                'delete_evidence': False,
                'approve_evidence': False,
                'submit_review': False,
                'view_reviews': False,
                'view_entities': True,
                'view_evidences': True,
                'export_report': True,
                'manage_users': False,
                'manage_baselines': False
            }
        }
        return permissions.get(role, permissions['viewer'])