# 项目记忆：RiskAlertIMS

## 关键架构决策

### 数据库命名规则调整：去除 risk_alert 前缀（2026-08-22）
- 需求：数据库名称不再使用 `risk_alert` 前缀，保留 `individual`/`collective` 作为平台区分标识；默认库名改为 `default`。
- 新命名：individual 库 `individual_<名称>.db`（默认 `individual_default.db`）；collective 库 `collective_<名称>.db`（默认 `collective_default.db`）。
- 实现：`config/settings.py` 的 `INDIVIDUAL_DB_PREFIX` 改为 `individual`，`DATABASE_PATH` 改为 `individual_default.db`；`DatabaseManager` 新增 `_normalize_stem`（导入旧格式库时剥离 `risk_alert_` 前缀）与 `_dest_db_path`（缺前缀自动补全并避重），新建/打开/导入/重命名统一走新命名规则。
- 存量迁移：`risk_alert_individual_26710.db → individual_26710.db`、`risk_alert_individual.db → individual_default.db`、`risk_alert_collective.db → collective_default.db`，对应证据目录 `storage/evidence_*` 与 `data/database_config.json` 同步更新；打包版 `dist/RiskAlertIMS/Internal/` 同步迁移；无平台标识的旧 `risk_alert.db` 保持不动。
- 界面命名清理：导出 zip 默认文件名由 `risk_alert_export_*` 改为 `export_*`，证据报告导出目录由 `Documents/risk_alert_reports` 改为 `Documents/reports`。

### 重命名当前数据库（2026-08-22）
- 需求：菜单提供「重命名当前数据库」功能，重命名后数据完整保留。
- 实现：`services/database_manager.py` 新增 `DatabaseManager.rename_database`——库文件与对应证据目录 `storage/evidence_<库名>/` **同步改名**（二者必须一致，否则附件失效）；重命名后保持其活动库状态并更新 `database_config.json` 的上次使用记录；名称沿用 `individual_<名>.db` 命名约定并自动避重；**默认库不可重命名**（与删除规则一致，避免默认回退路径失效）；证据目录改名失败时回滚库文件改名，避免半套状态。
- UI：`ui/main_window.py` 数据库菜单新增「重命名当前数据库…」，复用 `_rebind_services` + `_reload_after_db_change` 刷新。
- 测试：`tests/test_core.py` 新增重命名用例（库/证据目录同步、活动库与配置保持、默认库拒绝），测试环境补充隔离 DATA_DIR/STORAGE_DIR/配置路径。

### 打包发布结构：Main + Internal（2026-08-11）
- 需求：PyCharm 源码开发与 exe 使用并存；升级 exe 时不得误删数据。
- 目录结构：`RiskAlertIMS/Main/` 放程序（exe + _internal，升级时整体替换），`RiskAlertIMS/Internal/` 放数据（data/ + storage/，升级永不触碰）。
- 实现：`config/settings.py` 新增 `FROZEN = getattr(sys, 'frozen', False)` 判定——exe 运行时 `DATA_ROOT = dirname(dirname(sys.executable))/Internal`（即 Main 同级 Internal）；源码运行时 `DATA_ROOT = 项目根目录`（行为不变）。DATA_DIR / STORAGE_DIR / ACCOUNTS_DB_PATH / 回收站等路径继续从 DATA_ROOT 派生，其余代码零改动。
- 打包：PyInstaller 6.21 onedir 模式（--windowed），产物位于 `dist/RiskAlertIMS/Main/`；首次发布将开发环境 `data/individual_26710.db` 复制到 `Internal/data/`，并预置 `database_config.json` 指向该库（启动时自动恢复为活动库，14 实体 / 14 证据）。
- 冒烟验证：exe 启动正常、`Internal/data/accounts.db` 自动创建并种子默认管理员 admin/123456、数据库与配置完整落位。
- 升级约定：只替换 Main 文件夹，Internal 保持不动即可无损升级。

### 多数据库管理（2026-08-10）
- 需求：程序可开启多个风险数据库并自由切换，始终只有一个处于活动状态。
- 实现：`services/database_manager.py`（DatabaseManager 单例）管理新建/打开/切换/删除；`config/active_db.py` 保存当前活动库状态，各 Repository 默认绑定它。
- 命名约定：individual 库统一放 `data/` 且文件名以 `individual` 前缀开头（`collective_default.db`、旧 `risk_alert.db` 不会被列入管理列表，绝不触碰）。
- 每个库对应独立证据目录 `storage/evidence_<库名>/`，避免不同库实体 ID 冲突导致证据串库。
- 删除数据库 = 移入 `data/recycle_bin/`（可恢复），默认库不可删除。
- 启动时通过 `data/database_config.json` 恢复上次使用的库。
- 仅开发 individual 方向，collective 内容一律不动。

### 全局账户系统（2026-08-10）
- 需求：账户系统与风险数据库解耦，切换任意数据库无需重新登录。
- 实现：`repositories/account_repo.py`（AccountRepository）操作系统级账户库 `data/accounts.db`，仅含 users 表；`services/auth_service.py` 改绑账户库。
- 首次创建账户库时自动从默认风险库迁移既有账号，无账号则种子默认管理员 admin/123456。
- 当前采用「全局统一角色」模型，预留按库分配角色（user_db_access）的扩展空间。
- 风险库仍保留空 users 表（导入导出格式兼容需要），但不再向风险库写入账号。

### 导入 zip 两选一（2026-08-10，原三选一变更）
- 「导入数据库…」提供两种方式：并入当前库 / 作为新库加入（原「替换当前库」已废弃，其覆盖式 `DatabaseService.import_database` 已删除）。
- 并入（`DatabaseService.merge_import`）：实体按「昵称+类型+领域」或「真名（非空）」双查重，已存在则跳过实体、其证据并入同名实体；带文件证据按文件内容哈希判定重复——重复证据仍并入并写入 `duplicate_evidences` 表（新表，供后期人员处理）；**zip 库已有的重复证据记录也一并导入**（id 新生成、证据 ID 原样保留、entity_id 经 id_map 映射、历史信息保留）；被驳回证据一并并入；并入后刷新受影响实体威胁等级；ID 通过 id_map 映射到当前库。
- 作为新库加入：zip 库复制入库（individual 前缀自动避免重名），**不覆盖任何现有库**；导入成功后 UI 询问是否切换为新活动库（默认是），选否则原活动库不变。切换与替换区别：切换仅改活动库指针、原文件保留可随时切回；原「替换」为覆盖文件不可恢复，已移除。

### baseline 概念（2026-08-10）
- 已完全移除（individual 分支）：删除 models/baseline.py、repositories/baseline_repo.py、settings.DEFAULT_BASELINE、权限 manage_baselines，证据模型/报告/导入导出均不再有 baseline 字段，schema 不再建 baselines 表。
- 真实库已迁移去除 baseline 列（迁移前备份于回收站）。
- **不做任何兼容迁移**：用户确认 individual 与 collective 平台的数据库不会互相在对方分支使用，schema 不再内置旧库迁移逻辑。

### 导入平台校验（2026-08-10）
- 需求：导入数据库（zip 四入口：preview/替换/新库/并入）时判断库是否属于当前平台，不属于则停止导入并给出明确警告。
- 实现：`DatabaseService._detect_platform`——`duplicate_evidences` 为个人版特征表（正向识别，避免真实库历史遗留空 reviews 表被误判），`reviews` 为集体版特征表；`_validate_platform` 不匹配时 raise ValueError（含平台中文名与 reviews 表说明）。
- 依据：collective 分支 DatabaseRepository 组合 ReviewRepository（reviews 表），无 duplicate_evidences 表；真实个人版库含历史遗留空 reviews/rejected_reviews 表但已确认不参与业务。

### 待定区域展示重复证据记录（2026-08-10）
- 入口：主页 → 管理 → 待定区域（原仅展示被驳回证据）。
- 实现：`repositories/duplicate_repo.py`（DuplicateRepository：get_all_duplicates / delete_duplicate）组合进 DatabaseRepository；EvidenceService 加 get_all_duplicate_records / delete_duplicate_record；`_show_rejected_panel` 改为 ttk.Notebook 两标签页——「被驳回证据」（原逻辑不变，保留恢复/永久删除）与「重复证据记录」（展示关联实体昵称、导入/已有证据 ID、来源、描述、文件哈希、导入来源、合并时间，可删除记录）。

### 证据来源字段可空（2026-08-10）
- 数据库结构：`evidences` 和 `rejected_evidences` 表 `source` 字段从 NOT NULL 改为可空；新增自动迁移逻辑（`create_tables` 时检测旧表并重建复制数据）。
- UI 调整：去除来源必填校验（仅严重程度必填）；证据/驳回详情空值显示「未填写」；报告正文/详情来源空值兜底。

### 单实例运行（2026-08-10）
- 实现：`main.py` 启动入口用 Windows 命名互斥体（`CreateMutexW`）实现单例——首个实例正常启动；重复启动时检测到互斥体已存在，弹出原生提示框「程序已在运行中」并退出。互斥体句柄全局持活，进程崩溃/强杀时系统自动释放。

### 风险评级规则（2026-08-10）
- 综合评分 = (法律+道德)/2 × 严重程度权重（轻微1.0 / 中等1.5 / 严重2.0 / 极严重3.0）。
- 实体评级 ≥ 最严重证据对应等级，避免高分证据被多条低严重度证据拉平。
- 仅 approved 证据参与评级；individual 无审核环节，上传证据即 approved；编辑保持原状态。

### 证据评分滑块（2026-08-10）
- 法律/道德评分滑块改为 Canvas 自绘组件 `ScoreSlider`（`ui/main_window.py`），抛弃 ttk.Scale 因内部 padding 导致刻度与滑块不对齐的问题。
- 三种交互：点击数字刻度→设置对应整数评分；点击轨道任意位置→按位置线性映射并 snap 到 0.1；拖动滑块→0.1 步进。
- 0 值显示为"0"（非"未评分"），保存时映射为 None（后端语义未评分）；编辑模式始终更新评分字段。
- 滑块样式：滑块手柄宽度 14px、高度 ±7px；底部数字字体 12pt、颜色 #333333；画布高度 44px 以适配字体。
- `ScoreSlider.__init__` 获取父容器背景色时需兼容 ttk.Frame（cget 失败或返回空时通过 ttk::style lookup，最终兜底 `SystemButtonFace`）。

### 术语统一与筛选条件扩展（2026-08-10）
- 全代码库将面向用户的"对象"文案统一改为"实体"（UI 文本、提示框、报告、注释、测试断言），数据库字段名不变。
- `EntityFilterDialog.FILTER_FIELDS` 新增「领域细分」(`scope_detail`, text_mode) 和「描述」(`description`, text_mode) 作为筛选条件；`_restore_filters` 同步恢复。
- 后端 `EntityRepository.filter_entities` 新增 `scope_detail/scope_detail_mode`、`description/description_mode` 形参，复用 `_add_text_condition` 实现完全/包含/分词/正则四种匹配。

## 重要教训

### settings 动态读取（2026-08-10）
- `config/active_db.py` 曾经在模块顶部 `from config.settings import DATABASE_PATH` 绑定值，导致测试/脚本 monkeypatch settings 失效，Repository 实际操作了真实数据库造成污染。
- 教训：路径类配置必须运行时动态读取（`import config.settings as settings` 然后 `settings.DATABASE_PATH`），严禁模块级绑定快照；任何涉及真实数据的脚本/测试必须先确认隔离有效。

### sqlite3 连接释放（2026-08-10）
- Python sqlite3 的 `with sqlite3.connect(...) as conn` 只提交事务、不关闭连接，Windows 下文件删除会报占用错误。
- 教训：统一显式 `conn.close()`（try/finally 或上下文内 close）。

## 测试约定
- 单元测试 `tests/test_core.py` 通过 monkeypatch `config.settings` 的 DATABASE_PATH/FILE_STORAGE_PATH/ACCOUNTS_DB_PATH 隔离到临时文件；依赖 active_db 动态读取生效。
