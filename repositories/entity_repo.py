from models.entity import Entity
from repositories.base_repo import BaseRepository


class EntityRepository(BaseRepository):
    """Entity（风险实体）数据库操作"""

    def get_entity_by_id(self, entity_id):
        row = self._execute_query('SELECT * FROM entities WHERE id = ?', (entity_id,))
        if row:
            return Entity.from_dict(dict(row))
        return None

    def get_entity_by_nickname(self, nickname):
        row = self._execute_query('SELECT * FROM entities WHERE nickname = ?', (nickname,))
        if row:
            return Entity.from_dict(dict(row))
        return None

    def get_all_entities(self):
        rows = self._execute_query('SELECT * FROM entities ORDER BY created_at DESC', fetch_all=True)
        return [Entity.from_dict(dict(row)) for row in rows]

    def search_entities(self, keyword):
        query = '''
            SELECT * FROM entities 
            WHERE nickname LIKE ? OR real_name LIKE ? OR description LIKE ? OR scope LIKE ?
            ORDER BY created_at DESC
        '''
        params = (f'%{keyword}%', f'%{keyword}%', f'%{keyword}%', f'%{keyword}%')
        rows = self._execute_query(query, params, fetch_all=True)
        return [Entity.from_dict(dict(row)) for row in rows]

    def create_entity(self, entity):
        self._execute_update('''
            INSERT INTO entities (id, nickname, real_name, entity_type, scope, scope_detail, description, threat_level, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            entity.id, entity.nickname, entity.real_name, entity.entity_type,
            entity.scope, entity.scope_detail, entity.description,
            entity.threat_level, entity.created_at, entity.updated_at
        ))

    def update_entity(self, entity):
        from datetime import datetime
        entity.updated_at = datetime.now().isoformat()
        self._execute_update('''
            UPDATE entities 
            SET nickname=?, real_name=?, entity_type=?, scope=?, scope_detail=?, description=?, threat_level=?, updated_at=?
            WHERE id=?
        ''', (
            entity.nickname, entity.real_name, entity.entity_type,
            entity.scope, entity.scope_detail, entity.description,
            entity.threat_level, entity.updated_at, entity.id
        ))

    def delete_entity(self, entity_id):
        self._execute_update('DELETE FROM evidences WHERE entity_id = ?', (entity_id,))
        self._execute_update('DELETE FROM entities WHERE id = ?', (entity_id,))

    def filter_entities(self, nickname=None, nickname_mode='contains',
                        real_name=None, real_name_mode='contains',
                        entity_type=None, scope=None, threat_level=None,
                        scope_detail=None, scope_detail_mode='contains',
                        description=None, description_mode='contains'):
        """按条件筛选Entity，所有参数可选"""
        conditions = []
        params = []

        # 昵称匹配
        if nickname and nickname_mode:
            self._add_text_condition(conditions, params, 'nickname', nickname, nickname_mode)

        # 真名匹配
        if real_name and real_name_mode:
            self._add_text_condition(conditions, params, 'real_name', real_name, real_name_mode)

        # 领域细分匹配
        if scope_detail and scope_detail_mode:
            self._add_text_condition(conditions, params, 'scope_detail', scope_detail, scope_detail_mode)

        # 描述匹配
        if description and description_mode:
            self._add_text_condition(conditions, params, 'description', description, description_mode)

        if entity_type:
            conditions.append('entity_type = ?')
            params.append(entity_type)

        if scope:
            conditions.append('scope = ?')
            params.append(scope)

        if threat_level:
            conditions.append('threat_level = ?')
            params.append(threat_level)

        query = 'SELECT * FROM entities'
        if conditions:
            query += ' WHERE ' + ' AND '.join(conditions)
        query += ' ORDER BY created_at DESC'

        rows = self._execute_query(query, params, fetch_all=True)
        return [Entity.from_dict(dict(row)) for row in rows]

    def _add_text_condition(self, conditions, params, field, value, mode):
        """添加文本字段的匹配条件"""
        if mode == 'exact':
            conditions.append(f'{field} = ?')
            params.append(value)
        elif mode == 'contains':
            conditions.append(f'{field} LIKE ?')
            params.append(f'%{value}%')
        elif mode == 'token':
            # 分词匹配：按空格拆分后每个词做AND匹配
            tokens = value.split()
            for token in tokens:
                conditions.append(f'{field} LIKE ?')
                params.append(f'%{token}%')
        elif mode == 'regex':
            # 自定义正则表达式匹配
            conditions.append(f'{field} REGEXP ?')
            params.append(value)
