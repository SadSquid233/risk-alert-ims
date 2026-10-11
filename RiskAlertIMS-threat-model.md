# RiskAlertIMS 威胁模型

## Executive summary

本仓库（individual 分支，Tkinter 桌面应用 + SQLite）的最高风险集中在**不可信 zip 导入路径**：`zipfile.extractall` 与随后的证据文件复制未校验 zip 条目名和库内 `file_path`，在"用户会导入他人/网络 zip"这一已确认前提下，可被构造为**任意文件读写**，进而实现持久化代码执行。其次是**默认管理员凭据（admin/123456）未强制修改**与**无盐 SHA-256 口令哈希**，在已确认的局域网共用场景下可被本地用户轻易利用。报告导出与上传附件存在同类文件名路径穿越（中危）。正面控制良好：SQL 全参数化、UUID 主键、上传大小限制、多库隔离、单实例互斥、导入平台校验；且无任何网络监听面，远程攻击者无法直接触达。

## Scope and assumptions

### 范围内

- individual 分支全部运行时源码：`main.py`、`config/`、`models/`、`repositories/`、`services/`、`ui/`、`utils/`。

### 范围外

- collective 分支的深度分析（按用户指示：仅做方向性提示，不深入）。
- `build/`、`dist/`、`tests/`、`data/` 内的实际数据文件、`storage/` 实际附件。
- CI / 构建 / 发布工具链。

### 假设（含用户确认）

1. individual 预期在**单机或局域网**环境使用，可能多人共用一台机器或共享数据库文件（用户确认"会"）。
2. 用户会导入**他人提供或网上下载的 zip 数据库包**（用户确认"会有这种情况"）——zip 是首要不可信输入。
3. individual 数据为个人自用、**无需合规保护**（用户确认）；但机密性仍受本机其他用户与文件泄露影响。
4. collective 预期**互联网部署且需要适当保护**，但非主力开发方向；本模型仅给出方向性结论，不作深入分析。
5. 攻击者无远程网络入口（代码无 socket/server/listener），只能通过文件（zip/db/附件）、共享机器或诱导用户交互触达。
6. 本机 SQLite 与证据文件均明文存储；假设操作系统用户权限即信任边界，未启用磁盘加密（BitLocker/EFS）。

### 影响风险排序的未决问题

- collective "互联网部署"的具体形态（改造为服务端？共享服务器？多实例分发？）——确认后将显著改变其威胁模型。
- individual 局域网的具体共用方式（远程桌面 / 共享文件夹 / 多人同机）——影响本地攻击者模型强度。

## System model

### Primary components

- **GUI 层** `ui/`（`auth_window.py`、`main_window.py`）：Tkinter；收集用户输入、展示数据；权限控制（按钮禁用）主要在此层。
- **服务层** `services/`（auth/entity/evidence/database/report/risk/database_manager）：业务逻辑与数据流编排。
- **数据访问层** `repositories/`（`base_repo.py` 与各子仓库）：SQLite 读写，全部参数化查询。
- **数据存储**：`data/accounts.db`（全局账户）、`data/individual_*.db`（风险数据）、`storage/evidence_*/`（附件）、`data/recycle_bin/`（软删除：删除库与软删除的附件）、`data/staging/`（附件暂存区，含 `index.json` 原证据关联信息）。
- **外部集成**：系统浏览器（`webbrowser.open`）、OS 文件系统、zip 文件解析。

### Data flows and trust boundaries

- 用户输入 → GUI → 服务层：凭证、实体/证据文本、附件路径；通道为本机进程内调用；GUI 层做必填校验，服务层除文件大小外无严格 schema 校验。
- 不可信 zip → `database_service`：解压、解析 db、复制证据文件；**zip 条目名与 db 内 `file_path` 均视为不可信**，当前无条目名校验、无解压体积限制。
- 附件上传 → `file_storage_repo`：仅 `MAX_FILE_SIZE` 大小限制，无扩展名/MIME 白名单；正常路径经 basename + 哈希重命名，安全。
- 服务层 → 数据访问层 → SQLite：参数化 SQL；拼接的字段名均来自内部常量。
- 报告导出 → OS 文件系统：`nickname`/`original_filename` 拼入路径，存在穿越风险。
- 系统浏览器 ← `webbrowser.open(evidence.source)`：仅 `http://`/`https://` 前缀放行。
- 局域网/共用机器：其他本地用户可接触应用与数据文件，构成独立信任边界。

#### Diagram

```mermaid
flowchart TD
    subgraph U["用户与局域网"]
        A["GUI 界面"]
        J["其他本地用户"]
    end
    subgraph Z["外部输入"]
        B["zip 数据库包"]
        C["证据附件"]
    end
    subgraph App["桌面应用"]
        D["服务层"]
        E["数据访问层"]
    end
    G["SQLite 数据库"]
    H["本地证据存储"]
    I["系统浏览器"]
    A -->|输入| D
    J -->|共享访问| G
    B -->|导入解压| D
    C -->|上传| D
    D -->|调用| E
    E -->|参数化SQL| G
    D -->|读写文件| H
    D -->|打开来源| I
```

## Assets and security objectives

| Asset | Why it matters | Security objective (C/I/A) |
|---|---|---|
| 风险数据库（entities/evidences/rejected/duplicate） | 核心业务数据，含真名、描述、来源、评级 | 完整性 > 机密性 > 可用性 |
| 账户库 `accounts.db`（口令哈希、角色） | 认证边界；哈希泄露可离线破解，角色篡改可越权 | 机密性（哈希）、完整性（角色） |
| 证据附件 `storage/evidence_*/` | 可能含敏感截图/文档；可被路径穿越读写 | 机密性、完整性 |
| 本机用户文件 | 路径穿越的读写目标，可能被覆写或外泄 | 完整性、机密性 |
| 程序与数据目录（Main/Internal 结构） | 升级一致性、数据持久化 | 完整性、可用性 |
| 审计痕迹（last_login、recycle_bin、duplicate 记录） | 仅有的追溯能力，当前不完整 | 完整性 |

## Attacker model

### Capabilities

- 构造恶意 zip（含 `../` 条目、伪造 db、畸形 `file_path`/`original_filename`/`nickname`），诱导用户导入。
- 与 individual 共用机器/共享文件的其他本地用户：可读 `data/`、`storage/`，可启动应用，可尝试默认凭据。
- 社工：诱导用户点击"打开来源"、导出报告 zip、导入 zip。

### Non-capabilities

- 无远程网络攻击面（无 socket/server/listener），无法远程直连。
- 无法越过操作系统用户权限边界（除非应用以管理员运行，或路径穿越落在用户可写位置）。
- 无法注入进程/篡改内存（标准桌面进程模型）。

## Entry points and attack surfaces

| Surface | How reached | Trust boundary | Notes | Evidence |
|---|---|---|---|---|
| zip 导入（预览/新库/并入） | 用户选择文件导入 | OS 文件边界 → 应用 | 解压与复制未校验条目名/路径 | `services/database_service.py:90,133,185,271-275,333-337` |
| 证据附件上传 | GUI 文件对话框 | 用户输入 → 存储 | 仅大小限制 | `repositories/file_storage_repo.py` `save_file` |
| 登录/注册 | GUI | 用户 → 认证 | 无失败限制、默认凭据 | `services/auth_service.py` `login/register` |
| 报告导出 zip | GUI | 应用 → 文件系统 | 文件名路径穿越 | `services/report_service.py:244-245,257` |
| 打开来源 | 详情页按钮 | 应用 → 浏览器 | 仅 http/https 前缀校验 | `ui/main_window.py:1014,1025` |
| 本机文件系统直接访问 | 共享机器用户 | 无代码边界 | 明文库文件 | 全局 |

## Top abuse paths

1. 恶意 zip（`../` 条目或 db 内 `file_path=../../...`）→ `extractall`/`copy2` → 向启动目录等位置写文件 → 重启后代码执行（TM-001）。
2. 恶意 zip 指定 `file_path` 指向本机已知路径 → `copy2` 将其读入 `storage/` → 导出 zip 窃取该文件（TM-001）。
3. 默认凭据 `admin/123456` 未修改 → 共享机器用户直接以管理员登录 → 删除/篡改实体、证据、账号（TM-004）。
4. 读取共享机器上的 `accounts.db` → 离线爆破无盐 SHA-256 → 获取口令撞库（TM-003）。
5. 恶意 zip（高压缩比）→ 解压撑爆磁盘 → 应用与系统不可用（TM-007）。
6. 导入含畸形 `nickname`/`original_filename` 的数据 → 用户导出报告 zip → 越界写入本机文件（TM-002）。
7. 本地用户直接编辑 SQLite 的 `role` 字段或绕过 GUI → 服务层无鉴权 → 越权管理操作（TM-005）。
8. 导入 db 植入恶意 `source`（http 钓鱼链接）→ 用户点击"打开来源" → 浏览器打开恶意页（TM-009）。

## Threat model table

| Threat ID | Threat source | Prerequisites | Threat action | Impact | Impacted assets | Existing controls (evidence) | Gaps | Recommended mitigations | Detection ideas | Likelihood | Impact severity | Priority |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| TM-001 | 外部 zip（数据库包） | 用户导入含 `../` 条目或 db 中 `file_path` 含 `../` 的 zip | `extractall` 后按攻击者控制路径 `copy2` 读/写文件 | 以当前用户权限任意读/写文件，可写入启动项实现持久化 | 本机文件、证据存储、风险库 | 平台校验 `_validate_platform`；db 文件要求顶层无斜杠；上传 `MAX_FILE_SIZE` | 无 zip 条目名校验；`copy2` 源/目标路径未规范化 | 解压前逐条目校验（拒绝绝对路径与 `..`）；`file_path` 仅取 basename 且 `os.path.realpath` 后校验前缀在 storage 内 | 导入日志记录异常条目名；文件系统监控 | medium | high | critical |
| TM-002 | 实体昵称 / 附件原始文件名（可经导入注入） | 字段含 `../` 或绝对路径且用户执行报告导出 | `report_filename`/`original_name` 拼入 `os.path.join` 越界写 | 以用户权限在任意位置写入报告/证据副本 | 本机文件 | 无 | 无文件名净化 | 对 `nickname`/`original_filename` 执行 basename + 字符白名单 | 导出日志 | low-medium | medium | medium |
| TM-003 | 可读取 `accounts.db` 的本地用户 | 获取库文件 | 离线破解无盐 SHA-256 口令哈希 | 口令泄露、撞库 | 账户库 | 参数化查询、登录时哈希比较 | 无盐、无迭代 | 改用 PBKDF2-HMAC-SHA256（`hashlib.pbkdf2_hmac`）或 scrypt；存量哈希迁移 | 无（建议记录哈希算法版本） | medium | medium | medium |
| TM-004 | 知晓默认凭据者（文档公开、登录框预填） | 管理员未改密 | 以 `admin/123456` 登录 | 完全控制数据（删改实体/证据/用户） | 风险库、账户库 | 无强制改密机制 | 默认凭据不轮换 | 首次登录强制改密；种子随机密码；移除登录框预填 | 记录默认凭据登录告警 | high | high | high |
| TM-005 | 本地用户 / 绕过 GUI 的调用方 | 直接调用服务层或篡改 UI 状态 | 越权执行删除/编辑/管理 | 数据完整性破坏 | 风险库 | `get_user_permissions` + UI 按钮禁用（`ui/main_window.py`） | 服务层函数无用户上下文、无鉴权 | 服务层接收用户上下文并校验权限（individual 可降级，collective 必须） | 服务层操作审计日志 | low-medium | medium | low |
| TM-006 | 本地尝试者 | GUI 交互 | 暴力尝试密码 | 凭据猜测成功 | 账户库 | 无 | 无失败限制/锁定 | 失败计数 + 指数退避（本机低价值） | 登录失败日志 | low | low-medium | low |
| TM-007 | 恶意 zip（zip bomb） | 用户导入 | 高压缩比/海量条目解压 | 磁盘耗尽、应用不可用 | 磁盘、应用 | 无 | 无解压总量/条目数限制 | 限制解压总字节、条目数、单文件大小与压缩比 | 导入时统计解压体积 | medium | medium | medium |
| TM-008 | 上传/导入的文件 | 上传任意文件 | 存储任意类型文件（含可执行文件） | 社工诱导打开恶意附件 | 本机 | `MAX_FILE_SIZE` 大小限制；UI 文件对话框过滤器（可绕过） | 服务层无扩展名/MIME 白名单 | 按 `SUPPORTED_FILE_TYPES` 做扩展名 + 魔数校验 | 附件类型统计 | low | medium | low |
| TM-009 | 导入 db 中的 `source` 字段 | 用户点击"打开来源" | `webbrowser.open` 打开 http/https 链接 | 钓鱼、跟踪、信息泄露 | 用户 | http/https 前缀校验（`ui/main_window.py:1010-1025`） | 仅前缀匹配，未严格解析 URL | 用 `urllib.parse.urlparse` 严格校验 scheme 与 host | 无 | medium | low | low |
| TM-010 | 本机文件访问者 | 读取 `data/`、`storage/` | 直接读明文数据 | 敏感信息泄露 | 风险库、账户库、附件 | 无 | 明文存储 | individual：建议 BitLocker/EFS；collective：服务端加密 + 传输加密 | 无 | medium | low | low |
| TM-011 | 程序异常 | 任意异常触发 | `error.log` 相对 cwd 写入 traceback | 路径/文件信息泄露、污染 cwd | 本机 | 无 | 相对路径、无大小限制 | 日志写 `Internal/data/logs/`（或 `%LOCALAPPDATA%`）并轮转 | 无 | low | low | low |
| TM-012 | 用户输入的筛选正则 | 使用正则筛选模式 | `REGEXP` 逐行执行用户正则 | 复杂正则导致界面卡顿（ReDoS） | 应用可用性 | 无 | 无长度/复杂度限制 | 限制正则长度并简化量词；必要时改用其他匹配方式 | 无 | low | low | low |
| TM-013 | collective 互联网部署（方向性） | 按现状分发或改造为服务端 | 远程访问 | 缺少服务端鉴权/传输加密/速率限制/多租户隔离 | 全部资产 | 桌面单机架构 | 无网络边界设计 | 部署形态确认后需重新建模 | 暂不适用 | 待定 | 待定 | conditional-high |

## Criticality calibration

- **critical**：以现实可获得的输入（导入 zip）即可实现任意文件读写或代码执行；或远程可直接利用。
- **high**：认证边界可被轻易突破（默认凭据公开且预填）、口令哈希可离线破解、局域网共用下可导致数据被篡改。
- **medium**：需要用户配合或特定数据条件才能造成文件写/DoS（报告导出、zip bomb）、本地用户离线攻击。
- **low**：影响有限或需罕见前提（附件类型、URL 前缀、日志路径、登录爆破、正则 ReDoS）。

## Focus paths for security review

| Path | Why it matters | Related Threat IDs |
|---|---|---|
| `services/database_service.py` | zip 解压与证据复制路径穿越、无解压限制 | TM-001, TM-007 |
| `services/report_service.py` | 导出文件名路径穿越 | TM-002 |
| `services/auth_service.py`、`repositories/account_repo.py` | 口令哈希、默认凭据 | TM-003, TM-004 |
| `ui/main_window.py` | webbrowser 打开来源、UI 权限门控 | TM-009, TM-005 |
| `repositories/file_storage_repo.py` | 上传文件类型校验缺失 | TM-008 |
| `main.py` | 异常日志相对路径 | TM-011 |
| `repositories/entity_repo.py` | 用户正则无限制 | TM-012 |

## Notes on use

- 本模型基于 individual 分支当前代码（2026-08-12）；collective 部署形态确认后需单独建模。
- 修复优先级建议：TM-001（zip 路径穿越）与 TM-004（默认凭据）先行，随后 TM-003、TM-007。
