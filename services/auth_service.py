import hashlib
import hmac
from datetime import datetime
from repositories.account_repo import AccountRepository


class AuthService:
    """账户服务：基于全局账户库（与风险数据库完全解耦）"""

    def __init__(self):
        self.db_repo = AccountRepository()

    def _hash_password(self, password):
        return hashlib.sha256(password.encode()).hexdigest()

    def _verify_password(self, password, password_hash):
        """常量时间比较口令哈希，避免定时侧信道泄露口令差异"""
        return hmac.compare_digest(self._hash_password(password), password_hash)

    def login(self, username, password):
        user = self.db_repo.get_user_by_username(username)
        if not user:
            # 用户不存在时也执行一次哈希比较，均衡耗时，避免时序侧信道
            self._verify_password(password, '0' * 64)
            return None, '用户名或密码错误'

        if not self._verify_password(password, user.password_hash):
            return None, '用户名或密码错误'
        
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
        if not user or not self._verify_password(old_password, user.password_hash):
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
                'view_entities': True,
                'view_evidences': True,
                'export_report': True,
                'manage_users': True
            },
            'viewer': {
                'create_entity': True,       # 查看员可新建风险实体
                'edit_entity': False,
                'delete_entity': False,
                'create_evidence': True,     # 查看员可录入证据
                'edit_evidence': False,
                'delete_evidence': False,
                'approve_evidence': False,
                'view_entities': True,
                'view_evidences': True,
                'export_report': True,
                'manage_users': False
            }
        }
        return permissions.get(role, permissions['viewer'])
