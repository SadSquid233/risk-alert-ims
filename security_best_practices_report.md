# 安全最佳实践审查报告：RiskAlertIMS（individual 分支）

## 执行摘要

本项目是 Python 3.10+ / Tkinter / SQLite 的本地桌面应用，整体基础良好：SQL 全参数化、UUID 主键、上传大小限制、多库隔离、单实例互斥、导入平台校验。但存在 1 个严重、2 个高危问题：**zip 导入路径穿越**（导入恶意 zip 可导致任意文件读写，进而持久化代码执行）、**默认管理员凭据 admin/123456 未强制修改**、**口令以无盐 SHA-256 存储**。其余为中低危问题（报告导出路径穿越、zip 炸弹、权限仅 UI 层、附件类型未校验等）。建议按"严重 → 高危 → 中危"顺序修复，每批修复后运行 `python tests/test_core.py` 回归。

| 严重性 | 数量 | 编号 |
|---|---|---|
| Critical | 1 | SBP-001 |
| High | 2 | SBP-002, SBP-003 |
| Medium | 3 | SBP-004, SBP-005, SBP-006 |
| Low | 5 | SBP-007 ~ SBP-011 |
| 方向性提示 | 1 | SBP-012（collective） |

## 审查方法与范围

- 语言/框架：Python + Tkinter + SQLite + 标准库（zipfile/shutil/hashlib）。
- 说明：本技能参考目录中**没有 Python 桌面/Tkinter/SQLite 的专门安全文档**（仅有 Django/Flask/FastAPI 等 Web 框架文档），本报告基于通用 Python/SQLite/桌面应用安全最佳实践；报告中的确定高危项不依赖该说明。
- 范围：individual 分支源码；collective 分支仅作方向性提示（非主力开发方向，不深入）。
- 用户已确认：individual 会单机或局域网使用；会导入他人/网络下载的 zip；individual 数据个人自用无需合规保护；collective 预期互联网部署需保护。

## 已存在的良好实践（维持现状即可）

- **SQL 参数化**：`repositories/base_repo.py` 的 `_execute_query`/`_execute_update` 及全部子仓库均使用 `?` 占位符，未发现字符串拼接注入（`entity_repo.filter_entities` 拼接的字段名来自内部常量）。
- **主键用 UUID**：`models/entity.py`、`models/evidence.py`、`models/user.py` 均使用 `uuid.uuid4()`，不可枚举。
- **上传大小限制**：`repositories/file_storage_repo.py` `save_file` 检查 `MAX_FILE_SIZE`（10MB）。
- **文件重命名**：附件以内容哈希重命名存储，正常路径无用户可控文件名落盘。
- **多库隔离**：每库独立证据目录 `storage/evidence_<库名>/`。
- **单实例互斥**：`main.py` 用 Windows 命名互斥体防多开写坏库。
- **导入平台校验**：`database_service._validate_platform` 阻止跨平台库导入。
- **打开来源前校验**：`ui/main_window.py` 仅对 `http://`/`https://` 前缀的来源调用 `webbrowser.open`。
- **软删除**：删除数据库走 `data/recycle_bin/`；证据附件离开证据时按所选方式处理——软删除入 `data/recycle_bin/`、硬删除（写库成功后才抹掉）、或移入暂存区 `data/staging/`，均可恢复（硬删除除外）。

## Critical 严重问题

### SBP-001：zip 导入路径穿越 —— 任意文件读写

- **位置**：`services/database_service.py:90`、`133`、`185`（`zf.extractall(temp_dir)`）；`271-275`、`333-337`（`shutil.copy2(src_file, os.path.join(dest_dir, ev.file_path))`）。
- **影响（一句话）**：导入一个构造的 zip 数据库包，攻击者可读取本机任意路径的文件（拷入存储后导出窃取），或在任意用户可写位置写入文件（如启动目录），实现持久化代码执行。
- **成因**：
  1. `extractall` 未逐条校验 zip 成员名，`../` 或绝对路径条目可逃出临时目录；
  2. `merge_import` 中 `src_file = os.path.join(evidence_dir, original_entity_id, ev.file_path)` 与 `dest_path = os.path.join(dest_dir, ev.file_path)` 直接使用来自 zip 内数据库的 `file_path`，未规范化、未校验前缀。
- **修复建议**：
  - 解压前遍历 `zf.infolist()`，拒绝 `name` 含 `..` 或为绝对路径的成员（可用 `posixpath.normpath` 校验）；
  - 对 `file_path` 先取 `os.path.basename`，复制后用 `os.path.realpath` 确认仍在目标目录内；
  - 将"安全解压 + 安全复制"封装为单一入口，三个导入路径统一复用。

## High 高危问题

### SBP-002：默认管理员凭据 admin/123456 未强制修改

- **位置**：`repositories/account_repo.py:74-76`（种子默认管理员）；`ui/auth_window.py:44-45`（登录框预填）。
- **影响（一句话）**：在已确认的局域网/共用场景下，任何知道默认密码的人可直接以管理员登录，获得全部数据的删改权。
- **修复建议**：
  - 首次登录强制修改密码，或种子随机密码并在首次启动时展示一次性凭据；
  - 移除登录框密码预填；
  - 为已有库增加"检测到默认密码即提示修改"的引导。

### SBP-003：口令以无盐 SHA-256 存储

- **位置**：`services/auth_service.py:12-13`（`_hash_password`）；`repositories/account_repo.py:74`。
- **影响（一句话）**：SHA-256 无盐、无迭代，获取 `accounts.db` 后可极快离线爆破或查彩虹表，进而撞库其他系统。
- **修复建议**：
  - 改用 `hashlib.pbkdf2_hmac('sha256', ...)`（至少 100k 次迭代）或 `hashlib.scrypt`；
  - 密码哈希保存格式建议 `algorithm$iterations$salt$hash`，便于后续升级；
  - 提供存量哈希迁移：用户下次登录成功时用新算法重算并回写。

## Medium 中危问题

### SBP-004：报告导出文件名路径穿越

- **位置**：`services/report_service.py:244-245`（`report_filename = f'风险报告_{entity.nickname}.txt'`）、`257`（`dest_path = os.path.join(evidence_files_dir, original_name)`）。
- **影响**：实体昵称或附件原始文件名（可经 zip 导入注入 `../`）在用户导出报告时越界写入本机任意位置。
- **修复建议**：对 `nickname` 与 `original_filename` 执行 `os.path.basename` + 非法字符过滤（`\ / : * ? " < > |`），再拼路径。

### SBP-005：zip 解压无体积/条目限制（zip bomb）

- **位置**：`services/database_service.py:90`、`133`、`185`。
- **影响**：导入高压缩比 zip 可撑爆磁盘，导致应用与系统不可用。
- **修复建议**：解压前用 `zf.infolist()` 累计估算解压总字节数与条目数（按压缩率上限校验），超限即中止。

### SBP-006：权限仅在 UI 层执行，服务层无鉴权

- **位置**：`services/auth_service.py` `get_user_permissions`（权限定义）；`ui/main_window.py`（按钮禁用）；各 Service（无用户上下文）。
- **影响**：绕过 GUI（直接调用服务层、篡改数据库角色字段）即可执行删除/编辑/管理操作；局域网共用场景下风险上升。
- **修复建议**：服务层关键操作（删除/编辑/审核/用户管理）接收当前用户并校验权限；individual 可按需降级，collective 部署必须实现服务端鉴权。

## Low 低危问题

### SBP-007：证据文件类型未校验（仅大小限制）

- **位置**：`repositories/file_storage_repo.py` `save_file`（仅 `MAX_FILE_SIZE`）。
- **影响**：可上传/导入任意类型文件（含可执行文件），依赖用户自觉打开附件，存在社工风险。
- **修复建议**：服务层按 `config/settings.py` 已有的 `SUPPORTED_FILE_TYPES` 校验扩展名，并结合文件魔数（`magic` 或手工头字节）校验真实类型。

### SBP-008：登录无失败限制/锁定

- **位置**：`services/auth_service.py` `login`。
- **影响**：本地可无限次尝试口令（本机低价值，但共享机器上不应忽视）。
- **修复建议**：连续失败 N 次后递增退避；记录失败日志。

### SBP-009：来源 URL 仅前缀校验

- **位置**：`ui/main_window.py:1010-1025`（`startswith('http://') or startswith('https://')`）。
- **影响**：已挡住 `file://` 等危险 scheme，但恶意 http/https 钓鱼链接仍会被打开。
- **修复建议**：用 `urllib.parse.urlparse` 严格校验 scheme、netloc 非空；按需对 URL 做可读性提示。

### SBP-010：异常日志相对 cwd 写入

- **位置**：`main.py:100`（`open('error.log', 'w', ...)` 写 traceback）。
- **影响**：日志落在启动目录（exe 场景 cwd 不确定），可能污染工作目录、泄露路径信息；无大小轮转。
- **修复建议**：日志写入 `Internal/data/logs/error.log`（或 `%LOCALAPPDATA%`），按大小轮转。

### SBP-011：筛选正则无长度/复杂度限制

- **位置**：`repositories/entity_repo.py` `_add_text_condition` 的 `regex` 分支（`REGEXP` 逐行执行用户正则）。
- **影响**：复杂正则（如嵌套量词）在数据量大时可能导致界面长时间卡顿（ReDoS）。
- **修复建议**：限制正则长度（如 100 字符）并做简单量词复杂度检查；Python `re` 无超时机制，必要时改用其他匹配策略。

## 方向性提示（collective，暂不深入）

### SBP-012：互联网部署缺少网络边界设计

collective 预期部署并发布在互联网环境使用，但当前代码为桌面单机架构（Tkinter + 本地 SQLite），无服务端鉴权、传输加密、速率限制、多租户隔离。若按现状分发或改造为服务端，SBP-001/003/006 的严重性将整体上调，并需补充网络层威胁建模。按用户指示，本报告不对 collective 分支深入分析，待部署形态明确后另行审查。

## 修复路线建议

1. **第一批（建议立即）**：SBP-001（zip 路径穿越）、SBP-002（默认凭据）。
2. **第二批**：SBP-003（口令哈希）、SBP-004（报告导出穿越）、SBP-005（zip 炸弹）。
3. **第三批**：SBP-006 ~ SBP-011（按投入产出排序）。
4. 每批修复后运行 `python tests/test_core.py` 全量回归，并保持单个 commit 对应单个问题。

## 附注

- 行号基于当前 individual 分支（2026-08-12）代码；修复时请对照最新代码定位。
- 本报告与 `RiskAlertIMS-threat-model.md`（威胁模型）配套阅读。
