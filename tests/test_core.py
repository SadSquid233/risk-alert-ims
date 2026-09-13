import os
import sys
import io
import tempfile
import shutil

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.entity import Entity
from models.evidence import Evidence
from models.user import User
from services.auth_service import AuthService
from services.entity_service import EntityService
from services.evidence_service import EvidenceService
from services.report_service import ReportService
from services.risk_calculator import RiskCalculator, infer_severity
from config.settings import THREAT_LEVELS


class TestCore:
    def __init__(self):
        self.test_db_path = None
        self.test_storage_path = None
        self.setup_test_environment()
        
        self.auth_service = AuthService()
        self.entity_service = EntityService()
        self.evidence_service = EvidenceService()
        self.report_service = ReportService()
        self.risk_calculator = RiskCalculator()
        
        self.test_results = []
    
    def setup_test_environment(self):
        self.test_db_path = tempfile.mktemp(suffix='.db')
        self.test_storage_path = tempfile.mkdtemp()
        self.test_accounts_path = tempfile.mktemp(suffix='_accounts.db')
        self.test_data_dir = tempfile.mkdtemp()

        from config.settings import (
            DATABASE_PATH, FILE_STORAGE_PATH, ACCOUNTS_DB_PATH,
            DATA_DIR, STORAGE_DIR, DATABASE_CONFIG_PATH, RECYCLE_BIN_DIR,
            STAGING_DIR
        )
        self.original_db_path = DATABASE_PATH
        self.original_storage_path = FILE_STORAGE_PATH
        self.original_accounts_path = ACCOUNTS_DB_PATH
        self.original_data_dir = DATA_DIR
        self.original_storage_dir = STORAGE_DIR
        self.original_db_config_path = DATABASE_CONFIG_PATH
        self.original_recycle_bin_dir = RECYCLE_BIN_DIR
        self.original_staging_dir = STAGING_DIR

        import config.settings
        config.settings.DATABASE_PATH = self.test_db_path
        config.settings.FILE_STORAGE_PATH = self.test_storage_path
        config.settings.ACCOUNTS_DB_PATH = self.test_accounts_path
        config.settings.DATA_DIR = self.test_data_dir
        config.settings.STORAGE_DIR = self.test_storage_path
        config.settings.DATABASE_CONFIG_PATH = os.path.join(self.test_data_dir, 'database_config.json')
        config.settings.RECYCLE_BIN_DIR = os.path.join(self.test_data_dir, 'recycle_bin')
        config.settings.STAGING_DIR = os.path.join(self.test_data_dir, 'staging')

    def cleanup_test_environment(self):
        import config.settings
        config.settings.DATABASE_PATH = self.original_db_path
        config.settings.FILE_STORAGE_PATH = self.original_storage_path
        config.settings.ACCOUNTS_DB_PATH = self.original_accounts_path
        config.settings.DATA_DIR = self.original_data_dir
        config.settings.STORAGE_DIR = self.original_storage_dir
        config.settings.DATABASE_CONFIG_PATH = self.original_db_config_path
        config.settings.RECYCLE_BIN_DIR = self.original_recycle_bin_dir
        config.settings.STAGING_DIR = self.original_staging_dir

        if os.path.exists(self.test_db_path):
            os.remove(self.test_db_path)
        if os.path.exists(self.test_storage_path):
            shutil.rmtree(self.test_storage_path)
        if os.path.exists(self.test_accounts_path):
            os.remove(self.test_accounts_path)
        if os.path.exists(self.test_data_dir):
            shutil.rmtree(self.test_data_dir)
    
    def log_result(self, test_name, success, message):
        status = '✅' if success else '❌'
        self.test_results.append(f'{status} {test_name}: {message}')
        print(f'{status} {test_name}: {message}')
    
    def test_user_authentication(self):
        try:
            user, message = self.auth_service.login('admin', '123456')
            assert user is not None, '登录失败'
            assert user.username == 'admin', '用户名不正确'
            assert user.role == 'admin', '角色不正确'
            self.log_result('用户认证测试', True, f'登录成功：{user.username} ({user.role})')
            
            user2, message2 = self.auth_service.login('wrong', 'password')
            assert user2 is None, '错误凭据不应登录成功'
            self.log_result('错误凭据测试', True, '错误凭据正确拒绝')
        except AssertionError as e:
            self.log_result('用户认证测试', False, str(e))
        except Exception as e:
            self.log_result('用户认证测试', False, f'异常: {str(e)}')
    
    def test_user_register(self):
        try:
            import uuid
            unique_user = f'testuser_{uuid.uuid4().hex[:8]}'
            success, message = self.auth_service.register(unique_user, 'test123', 'viewer')
            assert success, f'注册失败: {message}'
            self.log_result('用户注册测试', True, f'注册成功：{message}')
            
            success2, message2 = self.auth_service.register(unique_user, 'test123')
            assert not success2, '重复用户名不应注册成功'
            self.log_result('重复注册测试', True, '重复用户名正确拒绝')
        except AssertionError as e:
            self.log_result('用户注册测试', False, str(e))
        except Exception as e:
            self.log_result('用户注册测试', False, f'异常: {str(e)}')
    
    def test_entity_management(self):
        try:
            entity = self.entity_service.create_entity(
                nickname='测试实体',
                entity_type='individual',
                scope='影视界',
                real_name='张三',
                description='测试用实体'
            )
            assert entity is not None, '创建实体失败'
            assert entity.nickname == '测试实体', '昵称不正确'
            assert entity.entity_type == 'individual', '类型不正确'
            self.log_result('创建实体测试', True, f'创建成功：{entity.nickname}')
            
            retrieved_entity = self.entity_service.get_entity(entity.id)
            assert retrieved_entity is not None, '获取实体失败'
            assert retrieved_entity.id == entity.id, 'ID不匹配'
            self.log_result('获取实体测试', True, '获取成功')
            
            updated_entity, message = self.entity_service.update_entity(
                entity.id,
                nickname='修改后的实体',
                scope='娱乐界'
            )
            assert updated_entity is not None, '更新实体失败'
            assert updated_entity.nickname == '修改后的实体', '更新失败'
            self.log_result('更新实体测试', True, f'更新成功：{message}')
            
            entities = self.entity_service.get_all_entities()
            assert len(entities) >= 1, '获取实体列表失败'
            self.log_result('获取实体列表测试', True, f'获取到 {len(entities)} 个实体')
            
            searched = self.entity_service.search_entities('测试')
            assert len(searched) >= 1, '搜索失败'
            self.log_result('搜索实体测试', True, f'搜索到 {len(searched)} 个实体')
            
            success, message = self.entity_service.delete_entity(entity.id)
            assert success, '删除实体失败'
            self.log_result('删除实体测试', True, f'删除成功：{message}')
        except AssertionError as e:
            self.log_result('实体管理测试', False, str(e))
        except Exception as e:
            self.log_result('实体管理测试', False, f'异常: {str(e)}')
    
    def test_evidence_management(self):
        try:
            entity = self.entity_service.create_entity(
                nickname='测试实体2',
                entity_type='individual',
                scope='测试'
            )
            
            evidence = self.evidence_service.create_evidence(
                entity_id=entity.id,
                source='测试来源',
                description='测试证据描述',
                severity='severe',
                legal_score=7,
                moral_score=6,
                tags=['测试', '示例']
            )
            assert evidence is not None, '创建证据失败'
            assert evidence.entity_id == entity.id, '实体ID不匹配'
            assert evidence.severity == 'severe', '严重程度不正确'
            self.log_result('创建证据测试', True, '创建成功')
            
            evidences = self.evidence_service.get_evidences_by_entity(entity.id)
            assert len(evidences) == 1, '获取证据列表失败'
            self.log_result('获取证据列表测试', True, f'获取到 {len(evidences)} 条证据')
            
            retrieved = self.evidence_service.get_evidence(evidence.id)
            assert retrieved is not None, '获取证据失败'
            self.log_result('获取证据测试', True, '获取成功')
            
            updated, message = self.evidence_service.update_evidence(
                evidence.id,
                source='修改后的来源',
                description='修改后的描述'
            )
            assert updated is not None, '更新证据失败'
            self.log_result('更新证据测试', True, f'更新成功：{message}')
            
            approved, message = self.evidence_service.approve_evidence(evidence.id)
            assert approved.status == 'approved', '审核失败'
            self.log_result('审核证据测试', True, f'审核成功：{message}')
            
            success, message = self.evidence_service.delete_evidence(evidence.id)
            assert success, '删除证据失败'
            self.log_result('删除证据测试', True, f'删除成功：{message}')
        except AssertionError as e:
            self.log_result('证据管理测试', False, str(e))
        except Exception as e:
            self.log_result('证据管理测试', False, f'异常: {str(e)}')

    def test_evidence_file_removal(self):
        """移除附件（软删除）：解除关联并把文件移入程序内回收站，可再重新关联"""
        import config.settings as settings
        try:
            entity = self.entity_service.create_entity(
                nickname='附件测试实体',
                entity_type='individual',
                scope='测试'
            )

            source_dir = tempfile.mkdtemp()
            source_file = os.path.join(source_dir, '证据源文件.txt')
            with open(source_file, 'w', encoding='utf-8') as f:
                f.write('测试附件内容')

            evidence = self.evidence_service.create_evidence(
                entity_id=entity.id,
                source='测试来源',
                description='附件测试',
                severity='moderate',
                legal_score=5,
                moral_score=5,
                file_path=source_file
            )
            assert evidence.file_path, '附件未保存'
            stored_path = self.evidence_service.file_repo.get_file(entity.id, evidence.file_path)
            assert stored_path and os.path.exists(stored_path), '证据文件未落盘'
            self.log_result('附件上传测试', True, f'附件已保存：{evidence.file_path}')

            updated, _ = self.evidence_service.update_evidence(
                evidence.id, file_path=None, detach_mode='soft')
            assert updated.file_path is None, '附件关联未解除'
            assert not updated.file_metadata, '附件元数据未清空'
            assert self.evidence_service.get_evidence(evidence.id).file_path is None, '重新读取后附件仍在'
            assert not os.path.exists(stored_path), '软删除后文件应已移出证据目录'
            recycled = os.listdir(settings.RECYCLE_BIN_DIR) if os.path.exists(settings.RECYCLE_BIN_DIR) else []
            assert any('证据源文件' in name for name in recycled), f'文件未进入回收站：{recycled}'
            self.log_result('移除附件测试（软删除）', True, f'关联已解除，文件已入回收站：{recycled}')

            re_added, _ = self.evidence_service.update_evidence(
                evidence.id, file_path=source_file, cut=False)
            assert re_added.file_path, '移除后重新添加附件失败'
            self.log_result('移除后重选附件测试', True, f'可再次关联：{re_added.file_path}')
        except AssertionError as e:
            self.log_result('附件移除测试', False, str(e))
        except Exception as e:
            self.log_result('附件移除测试', False, f'异常: {str(e)}')

    def test_evidence_file_recycle_and_rollback(self):
        """附件替换：旧副本进程序内回收站；写库失败：文件操作回滚"""
        from services.evidence_service import EvidenceSaveError
        import config.settings as settings
        try:
            entity = self.entity_service.create_entity(
                nickname='回滚测试实体', entity_type='individual', scope='测试')
            source_dir = tempfile.mkdtemp()
            file_a = os.path.join(source_dir, '附件A.txt')
            file_b = os.path.join(source_dir, '附件B.txt')
            for path, text in ((file_a, '附件A内容'), (file_b, '附件B内容')):
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)

            entity_dir = os.path.join(self.evidence_service.file_repo.storage_path, entity.id)
            os.makedirs(settings.RECYCLE_BIN_DIR, exist_ok=True)

            def make_evidence(source_path):
                return self.evidence_service.create_evidence(
                    entity_id=entity.id, source='来源', description='附件测试',
                    severity='moderate', legal_score=5, moral_score=5,
                    file_path=source_path)

            # 1) 替换附件：未指定处理方式时默认移入暂存区（并记录原证据信息）
            first = make_evidence(file_a)
            old_blob = self.evidence_service.file_repo.get_file(entity.id, first.file_path)
            self.evidence_service.update_evidence(first.id, file_path=file_b, cut=False)
            assert not os.path.exists(old_blob), '旧副本应已移出证据目录'
            staged = os.listdir(settings.STAGING_DIR)
            assert any('附件A' in name for name in staged), f'旧副本未进入暂存区：{staged}'
            old_record = next((r for r in self.evidence_service.get_staging_files()
                               if '附件A' in r['staged_name']), None)
            assert old_record and old_record.get('evidence_id') == first.id, '暂存区未记录原证据'
            self.log_result('替换附件-原附件默认进暂存区', True, f'暂存区：{staged}')

            # 1b) 指定软删除时改走回收站
            first = self.evidence_service.get_evidence(first.id)
            soft_blob = self.evidence_service.file_repo.get_file(entity.id, first.file_path)
            self.evidence_service.update_evidence(
                first.id, file_path=file_a, cut=False, detach_mode='soft')
            recycled = os.listdir(settings.RECYCLE_BIN_DIR)
            assert not os.path.exists(soft_blob), '旧副本应已移出证据目录'
            assert any('附件B' in name for name in recycled), f'旧副本未进入回收站：{recycled}'
            self.log_result('替换附件-指定软删除进回收站', True, f'回收站：{recycled}')

            # 2) 已在证据存储目录中的文件不允许再次导入
            recycled_file = os.path.join(settings.RECYCLE_BIN_DIR, recycled[0])
            assert self.evidence_service.is_storage_internal(old_blob), '存储目录内的文件应被识别'
            assert not self.evidence_service.is_storage_internal(recycled_file), '回收站文件不算存储目录内'
            try:
                make_evidence(old_blob)
                assert False, '存储目录内的文件不应被接受'
            except Exception as e:
                assert '证据存储目录' in str(e), f'提示信息不正确：{e}'
            self.log_result('存储目录内文件驳回', True, '再次导入被拒绝')

            # 3) 写库失败：复制回滚（删副本）、剪切回滚（移回原位）
            file_c = os.path.join(source_dir, '附件C.txt')
            with open(file_c, 'w', encoding='utf-8') as f:
                f.write('附件C内容')

            failing = EvidenceService()
            failing_dir = os.path.join(failing.file_repo.storage_path, entity.id)

            def boom(*args, **kwargs):
                raise RuntimeError('模拟写库失败')

            failing.db_repo.create_evidence = boom
            before_copy = sorted(os.listdir(failing_dir)) if os.path.exists(failing_dir) else []
            try:
                failing.create_evidence(entity_id=entity.id, source='失败', description='',
                                        file_path=file_c, cut=False)
                assert False, '应抛出保存失败异常'
            except EvidenceSaveError as e:
                assert '已删除本次复制的副本' in str(e), f'缺少回滚说明：{e}'
            assert os.path.exists(file_c), '复制回滚后源文件应仍存在'
            after_copy = sorted(os.listdir(failing_dir)) if os.path.exists(failing_dir) else []
            assert after_copy == before_copy, f'复制回滚后不应残留副本：{after_copy}'
            self.log_result('写入失败-复制回滚', True, '副本已删除，源文件保留')

            file_d = os.path.join(source_dir, '附件D.txt')
            with open(file_d, 'w', encoding='utf-8') as f:
                f.write('附件D内容')
            try:
                failing.create_evidence(entity_id=entity.id, source='失败', description='',
                                        file_path=file_d, cut=True)
                assert False, '应抛出保存失败异常'
            except EvidenceSaveError as e:
                assert '文件已移回原位置' in str(e), f'缺少回滚说明：{e}'
            assert os.path.exists(file_d), '剪切回滚后文件应回到原位置'
            self.log_result('写入失败-剪切回滚', True, '文件已移回原位置')
        except AssertionError as e:
            self.log_result('附件回收站与回滚测试', False, str(e))
        except Exception as e:
            self.log_result('附件回收站与回滚测试', False, f'异常: {str(e)}')

    def test_evidence_file_remove_modes(self):
        """移除附件的三种方式：软删除入回收站 / 硬删除（写库成功后才抹掉）/ 移入暂存区并记录关联信息"""
        import config.settings as settings
        try:
            entity = self.entity_service.create_entity(
                nickname='移除方式测试实体', entity_type='individual', scope='测试')
            source_dir = tempfile.mkdtemp()
            entity_dir = os.path.join(self.evidence_service.file_repo.storage_path, entity.id)

            def source(name, text):
                path = os.path.join(source_dir, name)
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)
                return path

            def make(path):
                return self.evidence_service.create_evidence(
                    entity_id=entity.id, source='来源', description='移除方式测试',
                    severity='moderate', legal_score=5, moral_score=5, file_path=path)

            # 硬删除：保存成功后文件从磁盘彻底消失，回收站不留副本
            hard = make(source('硬删除.txt', '硬删除内容'))
            hard_blob = self.evidence_service.file_repo.get_file(entity.id, hard.file_path)
            self.evidence_service.update_evidence(hard.id, file_path=None, detach_mode='hard')
            assert not os.path.exists(hard_blob), '硬删除后文件仍在证据目录'
            recycled = os.listdir(settings.RECYCLE_BIN_DIR) if os.path.exists(settings.RECYCLE_BIN_DIR) else []
            assert not any('硬删除' in name for name in recycled), f'硬删除不应在回收站留副本：{recycled}'
            self.log_result('移除附件-硬删除', True, '文件已彻底删除，回收站无残留')

            # 移入暂存区：文件出现在暂存区，证据目录不再有
            staged = make(source('暂存.txt', '暂存内容'))
            staged_blob = self.evidence_service.file_repo.get_file(entity.id, staged.file_path)
            self.evidence_service.update_evidence(staged.id, file_path=None, detach_mode='staging')
            staged_files = os.listdir(settings.STAGING_DIR) if os.path.exists(settings.STAGING_DIR) else []
            assert not os.path.exists(staged_blob), '移入暂存区后文件仍在证据目录'
            assert any('暂存' in name for name in staged_files), f'文件未进入暂存区：{staged_files}'
            self.log_result('移除附件-移入暂存区', True, f'暂存区：{staged_files}')

            # 软删除：文件进回收站，证据目录里不再保留
            soft = make(source('软删除.txt', '软删除内容'))
            soft_blob = self.evidence_service.file_repo.get_file(entity.id, soft.file_path)
            self.evidence_service.update_evidence(soft.id, file_path=None, detach_mode='soft')
            assert not os.path.exists(soft_blob), '软删除后文件仍在证据目录'
            recycled = os.listdir(settings.RECYCLE_BIN_DIR) if os.path.exists(settings.RECYCLE_BIN_DIR) else []
            assert any('软删除' in name for name in recycled), f'软删除文件未进回收站：{recycled}'
            assert entity_dir and os.path.exists(entity_dir)
            self.log_result('移除附件-软删除', True, f'文件已入回收站：{recycled}')

            # 暂存区记录：持久化原证据关联信息，便于后续恢复
            staged_records = self.evidence_service.get_staging_files()
            staged_record = next((r for r in staged_records
                                  if r['staged_name'].startswith('暂存_')), None)
            assert staged_record, f'暂存区索引缺少记录：{staged_records}'
            assert staged_record.get('evidence_id') == staged.id, '暂存区未记录原证据 ID'
            assert staged_record.get('entity_name') == entity.nickname, '暂存区未记录原实体名称'
            assert staged_record.get('original_filename') == '暂存.txt', '暂存区未记录原文件名'
            self.log_result('暂存区关联信息持久化', True, f"记录：{staged_record.get('original_filename')} / {staged_record.get('entity_name')}")
        except AssertionError as e:
            self.log_result('附件移除方式测试', False, str(e))
        except Exception as e:
            self.log_result('附件移除方式测试', False, f'异常: {str(e)}')

    def test_risk_calculation(self):
        try:
            evidence1 = Evidence(
                entity_id='test',
                source='test',
                description='test',
                severity='severe',
                legal_score=8,
                moral_score=7,
            )
            score1 = evidence1.calculate_comprehensive_score()
            # 严重程度权重：severe=2.0，(8+7)/2 × 2.0 = 15
            assert abs(score1 - 15.0) < 0.01, f'严重程度权重未生效：评分={score1}'
            self.log_result('证据综合评分测试', True, f'评分：{score1:.2f}（含严重程度权重）')

            evidence2 = Evidence(
                entity_id='test',
                source='test',
                description='test',
                severity='critical',
                legal_score=10,
                moral_score=10,
            )

            threat_level = self.risk_calculator.calculate_entity_threat_level([evidence1, evidence2])
            assert threat_level in THREAT_LEVELS, '威胁级别计算失败'
            self.log_result('威胁级别计算测试', True, f'威胁级别：{THREAT_LEVELS[threat_level]}')

            # 用户场景：单条极严重满分证据 → 极高风险
            critical_only = self.risk_calculator.calculate_entity_threat_level([evidence2])
            assert critical_only == 'critical', f'单条极严重满分证据评级错误：{critical_only}'
            self.log_result('极严重单证据评级测试', True, f'单条极严重满分证据 → {THREAT_LEVELS[critical_only]}')

            # 最高证据保底：低分极严重证据不被总分区间拉低
            low_critical = Evidence(
                entity_id='test', source='test', severity='critical',
                legal_score=1, moral_score=1,
            )
            guarded = self.risk_calculator.calculate_entity_threat_level([low_critical])
            assert guarded == 'critical', f'最高证据保底未生效：{guarded}'
            self.log_result('最高证据保底测试', True, f'低分极严重证据 → {THREAT_LEVELS[guarded]}')

            # 多条低严重度证据不拉平 severe 证据
            minor1 = Evidence(entity_id='test', source='test', severity='minor', legal_score=3, moral_score=2)
            minor2 = Evidence(entity_id='test', source='test', severity='minor', legal_score=2, moral_score=3)
            mixed = self.risk_calculator.calculate_entity_threat_level([minor1, minor2, evidence1])
            assert mixed == 'high', f'低严重度证据拉平评级：{mixed}'
            self.log_result('多证据保底测试', True, f'两条轻微+一条严重 → {THREAT_LEVELS[mixed]}')

            # 未录入评分与空证据
            no_score = Evidence(entity_id='test', source='test', severity='critical')
            assert no_score.calculate_comprehensive_score() == 0, '无评分证据应计 0 分'
            assert self.risk_calculator.calculate_entity_threat_level([]) == 'unrated', '无证据应未评级'
            self.log_result('边界情况测试', True, '无评分证据计 0 分，空证据未评级')
        except AssertionError as e:
            self.log_result('风险计算测试', False, str(e))
        except Exception as e:
            self.log_result('风险计算测试', False, f'异常: {str(e)}')

    def test_auto_severity(self):
        try:
            # 区间：均分 < 3 轻微；3~6 中等；6~8 严重；>= 8 极严重；无评分按 0（轻微）
            assert infer_severity(None, None) == 'minor', '无评分应推断为轻微'
            assert infer_severity(0, 0) == 'minor', '均分0推断错误'
            assert infer_severity(2, 2) == 'minor', '均分2推断错误'
            assert infer_severity(4, 4) == 'moderate', '均分4推断错误'
            assert infer_severity(5, 5) == 'moderate', '均分5推断错误'
            assert infer_severity(6, 6) == 'severe', '均分6推断错误'
            assert infer_severity(7, 7) == 'severe', '均分7推断错误'
            assert infer_severity(8, 8) == 'critical', '均分8推断错误'
            assert infer_severity(10, 10) == 'critical', '均分10推断错误'
            # 单边评分用有值的一侧
            assert infer_severity(3, None) == 'moderate', '仅法律评分3推断错误'
            assert infer_severity(None, 9) == 'critical', '仅道德评分9推断错误'
            self.log_result('自动推断严重程度测试', True,
                            '均分<3轻微/3~6中等/6~8严重/>=8极严重，无评分按0→轻微')
        except AssertionError as e:
            self.log_result('自动推断严重程度测试', False, str(e))
        except Exception as e:
            self.log_result('自动推断严重程度测试', False, f'异常: {str(e)}')

    def test_report_generation(self):
        try:
            entity = self.entity_service.create_entity(
                nickname='报告测试实体',
                entity_type='organization',
                scope='科技'
            )
            
            self.evidence_service.create_evidence(
                entity_id=entity.id,
                source='测试来源',
                description='测试描述',
                severity='moderate',
                legal_score=5,
                moral_score=4
            )
            
            report_data, message = self.report_service.generate_entity_report(entity.id)
            assert report_data is not None, '生成报告失败'
            assert 'title' in report_data, '报告格式不正确'
            assert 'entity' in report_data, '缺少实体信息'
            assert 'statistics' in report_data, '缺少统计信息'
            self.log_result('生成报告测试', True, f'生成成功：{report_data["title"]}')
            
            report_text = self.report_service.export_report_to_text(report_data)
            assert len(report_text) > 0, '报告内容为空'
            self.log_result('导出报告测试', True, f'报告长度：{len(report_text)} 字符')
        except AssertionError as e:
            self.log_result('报告生成测试', False, str(e))
        except Exception as e:
            self.log_result('报告生成测试', False, f'异常: {str(e)}')

    def test_rename_database(self):
        """重命名当前数据库：库文件与证据目录同步改名，活动库/配置保持指向新库"""
        from services.database_manager import database_manager
        from config.active_db import get_active_db_path, reset as reset_active_db
        from repositories.schema import create_tables
        import config.settings as settings
        try:
            reset_active_db()
            db_path = database_manager.create_database('rename_test')
            old_stem = os.path.splitext(os.path.basename(db_path))[0]
            old_evidence = os.path.join(settings.STORAGE_DIR, 'evidence_' + old_stem)
            os.makedirs(old_evidence)
            marker = os.path.join(old_evidence, 'marker.txt')
            with open(marker, 'w', encoding='utf-8') as f:
                f.write('x')

            database_manager.switch_to(db_path)
            new_path = database_manager.rename_database(db_path, 'renamed_db')
            assert os.path.exists(new_path), '重命名后库文件不存在'
            assert not os.path.exists(db_path), '原库文件未移除'
            assert os.path.basename(new_path).startswith(settings.INDIVIDUAL_DB_PREFIX), '新库名未遵循 individual 前缀约定'

            new_stem = os.path.splitext(os.path.basename(new_path))[0]
            new_evidence = os.path.join(settings.STORAGE_DIR, 'evidence_' + new_stem)
            assert os.path.exists(new_evidence), '证据目录未同步改名'
            assert not os.path.exists(old_evidence), '原证据目录未移除'
            assert os.path.exists(os.path.join(new_evidence, 'marker.txt')), '证据文件未随目录迁移'

            assert os.path.normpath(get_active_db_path()) == os.path.normpath(new_path), '活动库未保持指向新库'
            config = database_manager._load_config()
            assert config.get('last_database') == os.path.basename(new_path), '上次使用记录未更新'

            # 默认库不可重命名
            create_tables(settings.DATABASE_PATH)
            try:
                database_manager.rename_database(settings.DATABASE_PATH, 'any_name')
                assert False, '默认库不应允许重命名'
            except ValueError:
                pass

            self.log_result('重命名数据库测试', True, f'重命名成功：{os.path.basename(new_path)}')
        except AssertionError as e:
            self.log_result('重命名数据库测试', False, str(e))
        except Exception as e:
            self.log_result('重命名数据库测试', False, f'异常: {str(e)}')
        finally:
            reset_active_db()
    
    def run_all_tests(self):
        print('\n' + '=' * 60)
        print('           风险警示信息管理系统 - 单元测试')
        print('=' * 60 + '\n')
        
        self.test_user_authentication()
        self.test_user_register()
        self.test_entity_management()
        self.test_evidence_management()
        self.test_evidence_file_removal()
        self.test_evidence_file_recycle_and_rollback()
        self.test_evidence_file_remove_modes()
        self.test_rename_database()
        self.test_risk_calculation()
        self.test_auto_severity()
        self.test_report_generation()
        
        print('\n' + '=' * 60)
        print('                     测试结果汇总')
        print('=' * 60)
        
        passed = sum(1 for r in self.test_results if r.startswith('✅'))
        failed = sum(1 for r in self.test_results if r.startswith('❌'))
        
        for result in self.test_results:
            print(result)
        
        print(f'\n总计：{passed + failed} 项测试')
        print(f'通过：{passed} 项')
        print(f'失败：{failed} 项')
        
        if failed == 0:
            print('\n🎉 所有测试通过！')
        else:
            print('\n⚠️ 部分测试失败，请检查代码')
        
        self.cleanup_test_environment()
        
        return failed == 0


if __name__ == '__main__':
    tester = TestCore()
    success = tester.run_all_tests()
    sys.exit(0 if success else 1)

