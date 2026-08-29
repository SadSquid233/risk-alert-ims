# 项目记忆：RiskAlertIMS

## 项目开发现状

- 定位：风险警示信息管理系统，Git 双分支双产品——`individual`（个人版，当前主力开发方向）与 `collective`（集体版，非主力，仅做方向性讲解）。
- 技术栈：Python 3.10+ / Tkinter / SQLite / 本地文件存储；分层 models → repositories → services → ui，入口 `main.py`。
- 已完成能力（individual）：多数据库管理（新建/打开/切换/导入/导出/删除/重命名当前库）、全局账户库（与风险库解耦，首次自动种子默认管理员 `admin` / `123456`）、单实例互斥运行、风险评级与文本报告导出、Main/Internal 打包发布结构。
- 命名规则：数据库文件与用户可见命名不使用 `risk_alert` 前缀；individual 库 `individual_<名>.db`（默认 `individual_default.db`），collective 库 `collective_<名>.db`（默认 `collective_default.db`）；每个库对应独立证据目录 `storage/evidence_<库名>/`，库与证据目录必须同名同步。
- 实体类型：`个人 / 公司 / 组织 / 团体 / 地域 / 事物 / 其他`，按**登记形式**判定（公司=企业法人，组织=非企业登记单位，团体=无登记的人群集合）；释义见 README「实体字段」，录入界面「类型」右侧 `?` 按钮可查看。
- 打包发布：PyInstaller onedir，产物 `dist/RiskAlertIMS/Main/`（程序，升级整体替换），同级 `Internal/`（数据，升级永不触碰）；当前发布数据为 26710 库（14 实体 / 14 证据），`Internal/data/database_config.json` 预置指向该库。
- 安全现状：已产出 `security_best_practices_report.md`（SBP-001~012）与 `RiskAlertIMS-threat-model.md`；已修复登录/改密定时侧信道（`hmac.compare_digest` 常量时间比较 + 统一报错文案防账号枚举）；待优先修复 SBP-001（zip 导入路径穿越）、SBP-002（默认凭据未强制修改）。

## 重要教训

### settings 动态读取

- 历史问题：模块顶部 `from config.settings import DATABASE_PATH` 绑定快照，导致测试/脚本 monkeypatch 失效、Repository 污染真实数据库。
- 教训：路径类配置必须运行时动态读取（`import config.settings as settings` 再取 `settings.DATABASE_PATH`），严禁模块级绑定；涉及真实数据的脚本/测试必须先确认隔离有效。

### sqlite3 连接释放

- 历史问题：`with sqlite3.connect(...) as conn` 只提交事务、不关闭连接，Windows 下文件删除报占用错误。
- 教训：统一显式 `conn.close()`（try/finally 或作用域内关闭）。

### 指示与内容矛盾时先核实

- 事件（2026-08-30）：用户指示把实体类型释义帮助按钮放在「涉及范围」字段旁，但释义内容针对的是「类型」字段；实现时已察觉矛盾却按字面照做，导致返工一次。
- 教训：发现指示与需求内容/界面语义明显矛盾时，必须先指出矛盾并请求确认再执行；"按字面执行"不能凌驾于"合理质疑"之上。

## 测试约定

- `tests/test_core.py` 通过 monkeypatch `config.settings` 的 DATABASE_PATH / FILE_STORAGE_PATH / ACCOUNTS_DB_PATH / DATA_DIR / STORAGE_DIR / 配置路径隔离到临时文件；代码改动后必须全量跑通（当前 25 项用例）。
