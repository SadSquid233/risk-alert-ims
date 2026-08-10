from models.entity import Entity
from repositories.database_repo import DatabaseRepository
from repositories.file_storage_repo import FileStorageRepository
from services.risk_calculator import RiskCalculator
from utils.industry_utils import normalize_industry


class EntityService:
    def __init__(self):
        self.db_repo = DatabaseRepository()
        self.file_repo = FileStorageRepository()
        self.risk_calculator = RiskCalculator()

    def create_entity(self, nickname, entity_type, scope, real_name=None, description=None, scope_detail=None):
        normalized_scope = normalize_industry(scope)
        entity = Entity(
            nickname=nickname,
            entity_type=entity_type,
            scope=normalized_scope,
            scope_detail=scope_detail,
            real_name=real_name,
            description=description
        )
        self.db_repo.create_entity(entity)
        return entity

    def get_entity(self, entity_id):
        return self.db_repo.get_entity_by_id(entity_id)

    def get_entity_by_nickname(self, nickname):
        return self.db_repo.get_entity_by_nickname(nickname)

    def get_all_entities(self):
        return self.db_repo.get_all_entities()

    def search_entities(self, keyword):
        return self.db_repo.search_entities(keyword)

    def filter_entities(self, **filters):
        """按字段条件筛选对象"""
        return self.db_repo.filter_entities(**filters)

    def update_entity(self, entity_id, **kwargs):
        entity = self.db_repo.get_entity_by_id(entity_id)
        if not entity:
            return None, '实体不存在'

        if 'nickname' in kwargs:
            entity.nickname = kwargs['nickname']
        if 'real_name' in kwargs:
            entity.real_name = kwargs['real_name']
        if 'entity_type' in kwargs:
            entity.entity_type = kwargs['entity_type']
        if 'scope' in kwargs:
            entity.scope = normalize_industry(kwargs['scope'])
        if 'scope_detail' in kwargs:
            entity.scope_detail = kwargs['scope_detail']
        if 'description' in kwargs:
            entity.description = kwargs['description']

        self.db_repo.update_entity(entity)
        return entity, '更新成功'

    def delete_entity(self, entity_id):
        # 删除单个对象及其所有证据和文件
        entity = self.db_repo.get_entity_by_id(entity_id)
        if not entity:
            return False, '实体不存在'

        # 先删除文件存储中的所有证据文件
        self.file_repo.delete_entity_files(entity_id)
        # 再删除数据库中的对象（数据库层自动级联删除证据）
        self.db_repo.delete_entity(entity_id)

        return True, '删除成功'

    def batch_delete_entities(self, entity_ids):
        # 批量删除对象及其关联的所有证据和文件
        success_count = 0
        fail_count = 0

        for entity_id in entity_ids:
            # 逐个删除，确保每个对象的文件和数据都被清理
            success, _ = self.delete_entity(entity_id)
            if success:
                success_count += 1
            else:
                fail_count += 1

        if fail_count == 0:
            return True, f'成功删除 {success_count} 个对象'
        else:
            return False, f'成功删除 {success_count} 个对象，{fail_count} 个删除失败'

    def refresh_threat_level(self, entity_id):
        entity = self.db_repo.get_entity_by_id(entity_id)
        if not entity:
            return None, '实体不存在'

        # 实体评级仅统计已审核通过的证据（待审核/已归档不计入）
        evidences = self.db_repo.get_evidences_by_entity_id(entity_id, status='approved')
        threat_level = self.risk_calculator.calculate_entity_threat_level(evidences)
        entity.threat_level = threat_level
        self.db_repo.update_entity(entity)

        return entity, '风险等级已更新'
