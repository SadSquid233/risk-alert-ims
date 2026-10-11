# AGENTS.md - RiskAlertIMS 项目工作约定

## 项目简介

风险警示信息管理系统（个人版 individual）：Python 3.10+ / Tkinter / SQLite，分层结构为 models → repositories → services → ui，入口 `main.py`。

## 项目特有约定

- 仅开发 individual 方向；collective 分支内容一律不动。
- 功能修改不留余地：除非用户事先明确要求保留旧行为或兼容旧版本，否则直接按新需求实施，不维护旧格式/旧行为的兼容逻辑，不做多余的回退分支。
- 命名统一：数据库文件与用户可见命名一律不使用 `risk_alert` 前缀；individual 库遵循 `individual_<名>.db`（默认 `individual_default.db`）命名规则。
- UI 布局约定：主界面左侧窗口宽度固定（禁止拖动分隔条）；所有 Treeview 必须调用 `lock_treeview_columns()` 锁定列宽（禁止拖动/双击列分隔线调整），新增列表一律遵守。
- 项目记忆纪律：正常的功能迭代不逐条写入 `PROJECT_MEMORY.md`，功能落地后仅同步更新对应位置的表述（如 README、本文件架构速览）；只有值得沉淀的经验教训与关键决策才记入项目记忆，避免冗余。
- 指示核实：用户指示与内容矛盾时，先指出并确认，再执行；不盲目照做。

## 常用命令

- 单元测试：`python tests/test_core.py`（代码改动后必须全部通过）
- 打包发布：参照 README「打包发布」章节，PyInstaller onedir 产物位于 `dist/RiskAlertIMS/Main/`，数据在 `Internal/`；升级只替换 Main，Internal 永不触碰。
- 用户惯例（2026-09-13 明确）：功能改动完成后一律重新打包 exe 并 commit+push，无需再询问确认；打包按 README 流程，提交信息用中文。

## 架构速览

- 路径锚点：`config/settings.py` 的 `DATA_ROOT`——源码运行指向项目根目录，exe 运行指向 Main 同级 `Internal/`。
- 全局账户库：`data/accounts.db`（默认种子管理员 `admin` / `123456`，与风险数据库解耦）。
- 多数据库：`data/individual_*.db`，当前活动库由 `services/database_manager.py` 管理，各 Repository 默认绑定活动库。
- 外观主题：`ui/theme.py` 管理「跟随系统/浅色/深色」配色，偏好存于 `data/theme_config.json`；设置入口为菜单「设置 → 外观设置…」。
- 风险评级：综合评分 = (法律评分 + 道德评分) / 2 × 严重程度权重，实体评级取最高证据保底，仅 approved 证据参与。
- 证据附件：`repositories/file_storage_repo.py` 管理每库证据目录 `storage/evidence_<库名>/<实体ID>/`，文件名即内容哈希；附件离开证据时可选移入暂存区（`data/staging/`，含 `index.json` 关联信息）、软删除入回收站（`data/recycle_bin/`）或硬删除（写库成功后才抹掉）；存储目录内的文件禁止再次导入，附件由程序独占管理。
