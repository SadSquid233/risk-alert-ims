# Risk_Alert_IMS - 风险警示信息管理系统

致力于收录具有劣迹和黑历史的个人、组织、团体、地域、事物等内容的信息管理系统。

> 项目目前以 **Git 双分支双产品** 的形式演进：`individual`（个人版）与 `collective`（集体版）。
> 两个版本共用一套代码骨架（模型/仓库/服务分层），在权限体系与审核机制上按使用场景分化。

---

## 版本概览

| 维度 | `individual` 个人版 | `collective` 集体版 |
|------|--------------------|--------------------|
| **定位** | 个人单机使用 | 团体/多人协作使用 |
| **用户角色** | 管理员、查看员（两级） | 管理员、编辑员、查看员（三级） |
| **评审机制** | 无评审流程，上传证据默认直接审核通过，管理员可直接编辑评分 | 编辑员提交评审（法律评分+道德评分+评审意见），管理员审核 |
| **综合评分** | `(法律评分 + 道德评分) / 2 × 严重程度权重` | 加权综合（法律/道德/评审人评分加权汇总） |
| **待评审面板** | 无 | 有（评审菜单 → 待评审面板，集中展示所有待审核证据） |
| **证据状态流转** | 上传即通过（驳回进待定区域可恢复） | 待审核 → 评审 → 审核通过/驳回 → 已归档 |
| **数据库文件** | `data/risk_alert_individual.db` | `data/risk_alert_collective.db` |

两个版本均保留"待定区域"（删除/驳回的证据备份，可恢复或永久删除）。个人版的待定区域还包含「重复证据记录」标签页：展示数据库并入时发现的重复证据（关联实体、导入/已有证据 ID、来源、描述、文件哈希、导入来源、合并时间），供后期人员处理后删除记录。

---

## 功能特性

### 通用特性

- **实体管理**：管理各类实体（个人、组织、团体、地域、事物）
- **证据管理**：支持多种证据类型（图片、文档、音视频、URL等）
- **风险评估**：法律评分、道德评分、严重程度评估
- **数据查询**：支持按实体类型、领域、严重程度等多维度筛选
- **报告导出**：生成实体风险报告
- **多数据库支持**：可开启多个风险数据库并自由切换，始终只有一个处于活动状态
- **全局账户系统**：账号与风险数据库解耦，登录后切换任意数据库无需重新登录
- **单实例运行**：程序只允许单开（Windows 命名互斥体），重复启动会提示并退出，避免多开并发修改同一数据库导致数据错乱

### `individual` 个人版特有

- 角色精简为管理员/查看员，无评审环节
- 上传证据默认直接审核通过（approved），无待审核状态；编辑证据保持原状态
- **实体威胁等级**（仅统计已审核通过的证据）：
  - 单条证据综合评分 = `(法律评分 + 道德评分) / 2 × 严重程度权重`（轻微 1.0 / 中等 1.5 / 严重 2.0 / 极严重 3.0）
  - 实体评级 = 所有证据综合评分之和按阈值分段（低 ≤3 / 中 ≤10 / 高 ≤25 / 极高 >25），并**取最高证据保底**——评级不低于最严重证据对应的等级（轻微→低 / 中等→中 / 严重→高 / 极严重→极高），避免高分证据被多条低严重度证据拉平
  - 例：录入一条「极严重 + 法律10 道德10」证据 → 综合评分 30 → 实体极高风险
- 管理员通过**Canvas 自绘滑块**设置法律/道德评分（范围 0-10，步进 0.1），支持三种交互：
  - 点击数字刻度 → 直接设置对应整数评分
  - 点击轨道任意位置 → 按位置线性映射评分（如点击 0-1 中间 → 0.5）
  - 拖动滑块 → 实时 0.1 步进调整
  - 底部 0-10 刻度数字与轨道精确对齐，0 显示为"0"（而非"未评分"），保存时 0 值映射为 None

### `collective` 集体版特有

- 三级权限：编辑员负责评审，管理员负责最终审核，保证评分公正客观
- **待评审面板**：编辑员/管理员可通过"评审"菜单打开，集中查看所有待审核证据及评审人数，就地提交或查看评审
- 多人评审后由管理员审核定稿

---

## 技术栈

- **语言**：Python 3.10+
- **GUI框架**：Tkinter
- **数据库**：SQLite
- **文件存储**：本地文件系统

## 项目结构

```
Risk_Alert_IMS/
├── config/              # 配置文件
│   ├── settings.py      # 系统配置（含 PRODUCT_NAME 产品标识、数据库路径、多库/账户库配置）
│   └── active_db.py     # 当前活动数据库状态（由 DatabaseManager 维护，Repository 读取）
├── data/                # 数据库文件（按产品名隔离，见"数据库隔离"）
│   ├── risk_alert_individual*.db  # individual 方向的风险数据库（可多库并存）
│   ├── accounts.db      # 全局账户库（与风险数据库解耦）
│   ├── database_config.json # 记录上次使用的数据库
│   └── recycle_bin/     # 删除数据库时的程序内回收站
├── models/              # 数据模型
│   ├── entity.py        # 实体模型
│   ├── evidence.py      # 证据模型（含综合评分计算）
│   ├── user.py          # 用户模型
│   └── review.py        # 审核模型（仅 collective 分支存在）
├── repositories/        # 数据访问层
│   ├── schema.py        # 风险库表结构定义与建库函数
│   ├── base_repo.py     # 数据库基类（默认绑定当前活动库）
│   ├── database_repo.py # 风险库统一入口（组合各子仓库）
│   ├── account_repo.py  # 全局账户库操作
│   ├── entity_repo.py   # 实体数据访问
│   ├── evidence_repo.py # 证据数据访问（含待评审证据查询）
│   ├── user_repo.py     # 用户数据访问
│   ├── rejected_repo.py # 被驳回证据（待定区域）数据访问
│   ├── duplicate_repo.py# 重复证据记录数据访问
│   └── ...
├── services/            # 业务逻辑层
│   ├── database_manager.py # 多数据库管理器（新建/打开/切换/删除，记录上次使用）
│   ├── auth_service.py  # 认证与权限服务（基于全局账户库）
│   ├── database_service.py # 数据库导入导出（绑定当前活动库，含平台校验）
│   ├── entity_service.py # 实体服务
│   ├── evidence_service.py # 证据服务（含待定区域/重复证据记录）
│   ├── report_service.py # 报告生成
│   ├── risk_calculator.py # 风险计算
│   └── review_service.py  # 评审服务（仅 collective 分支存在）
├── ui/                  # 用户界面
│   ├── auth_window.py   # 登录/注册窗口
│   └── main_window.py   # 主窗口（含 ScoreSlider Canvas 自绘滑块组件、数据库管理菜单）
├── utils/               # 工具函数
│   └── industry_utils.py # 行业分类工具
├── storage/             # 证据文件存储（每库独立目录 evidence_<库名>/）
├── tests/               # 测试代码
├── main.py              # 程序入口（含单实例互斥体，禁止多开）
└── .gitignore           # Git忽略配置
```

## 快速开始

### 环境要求

- Python 3.10+
- Windows / macOS / Linux

### 克隆与选择版本

```bash
# 克隆仓库
git clone https://gitee.com/akdcoiqndoicjx/risk-alert-ims.git
cd risk-alert-ims

# 个人版
git checkout individual
python main.py

# 集体版
git checkout collective
python main.py
```

### 数据库隔离（重要）

两个版本的表结构不同（集体版含评审相关表），因此数据库**按产品名隔离**，互不干扰：

- 个人版 → `data/risk_alert_individual*.db`
- 集体版 → `data/risk_alert_collective.db`

该标识在 [config/settings.py](file:///config/settings.py) 中通过 `PRODUCT_NAME` 写死，**与 Git 分支无关**，对外发布后无需任何 Git 环境即可运行。

### 多数据库管理（`individual` 个人版）

程序可同时开启多个风险数据库，并在其中自由切换，**始终只有一个数据库处于活动状态**：

- **数据库文件**统一存放于 `data/`，以 `risk_alert_individual` 前缀命名，其余文件（如 collective 库）不会被列入管理列表
- **切换数据库**：菜单「数据库 → 切换数据库」，当前活动库以 ✓ 标记；切换后数据、证据、报告全部即时刷新
- **新建数据库**：菜单「数据库 → 新建数据库…」，输入名称创建空库（自动建表）并自动切换
- **打开数据库**：菜单「数据库 → 打开数据库…」，选择外部 `.db` 文件后**复制进数据目录统一管理**（不直接引用原文件，避免原文件移动/删除导致库失效）
- **导入数据库**：导入前自动校验平台归属——以 `duplicate_evidences`（个人版特征表）正向识别个人版库，以 `reviews`（集体版特征表）识别集体版库；若导入库不属于当前平台（如向个人版导入集体版库），将**停止导入并给出明确警告**。校验通过后可选两种方式——
  - **并入当前数据库**：实体按「昵称+类型+领域」或「真名」查重，已存在实体跳过、其证据并入同名实体；带文件证据按文件内容哈希判定重复，重复证据仍并入并记录到重复证据记录表（`duplicate_evidences`，供后期人员处理）；zip 库中已有的重复证据记录也会一并导入（实体 ID 映射到当前库）；被驳回的证据一并并入；并入完成后自动刷新受影响实体的威胁等级
  - **作为新库加入列表**：解包后作为独立数据库登记入库，**不覆盖任何现有库**（原活动库保留）；导入成功后询问**是否立即切换到该新库**，选否则保持当前活动库不变
- **导出当前数据库**：导出当前活动库及其证据文件为 zip 压缩包
- **删除数据库**：移入程序内回收站 `data/recycle_bin/`（可恢复），默认库不可删除
- **记住上次使用的库**：上次使用的数据库记录于 `data/database_config.json`，下次启动自动恢复

每个数据库对应**独立的证据目录** `storage/evidence_<库名>/`，避免不同库中实体 ID 相同导致证据文件串库。

### 全局账户系统

账号与风险数据库完全解耦，统一存储在系统级账户库 `data/accounts.db`（不属于任何风险数据库）：

- 登录、注册、用户管理均基于全局账户库，对所有风险数据库统一生效
- 切换任意数据库**无需重新登录**
- 首次运行时会自动将默认风险数据库中的既有账号迁移到全局账户库；无账号时自动创建默认管理员（`admin` / `123456`）
- 当前采用「全局统一角色」模型，已预留按库分配角色的扩展空间

## 打包发布（exe 使用版）

程序打包为 exe 后采用 **Main + Internal** 双目录结构，实现"程序与数据彻底分离"：

```
RiskAlertIMS/
├── Main/                          # 程序目录：exe + _internal，升级时整体替换
│   ├── RiskAlertIMS.exe
│   └── _internal/
└── Internal/                      # 数据目录：升级永不触碰
    ├── data/                      # 风险数据库、账户库、回收站、上次使用配置
    └── storage/                   # 证据文件（evidence_<库名>/）
```

### 路径定位规则

`config/settings.py` 通过 `sys.frozen` 判定运行形态：

- **PyCharm 源码运行**：数据放在项目根目录（`data/`、`storage/`），即开发环境
- **exe 打包运行**：数据放在 exe 同级 `Internal/` 目录（`Main` 的上一级），即使用环境

两个环境数据互不干扰，开发测试与正式使用各用各的数据。

### 升级约定（重要）

升级时**只替换 `Main` 文件夹**，`Internal` 原封不动，数据即无损保留。切勿整目录删除后解压新版，以免误删 `Internal`。

### 打包命令

```bash
python -m PyInstaller --noconfirm --clean --windowed --name RiskAlertIMS \
  --specpath build\RiskAlertIMS --distpath dist\RiskAlertIMS\Main \
  --workpath build\RiskAlertIMS\work main.py
```

打包后整理目录：将 `dist\RiskAlertIMS\Main\RiskAlertIMS\` 下的 `RiskAlertIMS.exe` 与 `_internal` 上移一层，得到标准 `Main` 结构。

### 首次发布数据准备

1. 创建 `Internal\data`、`Internal\storage`
2. 将开发环境中的目标数据库（如 `risk_alert_individual_26710.db`）复制到 `Internal\data\`
3. 在 `Internal\data\` 写入 `database_config.json`，使 exe 首次启动自动打开该库：

```json
{
  "last_database": "risk_alert_individual_26710.db"
}
```

账户库 `accounts.db` 无需复制，exe 首次启动会自动创建并种子默认管理员 `admin` / `123456`。

## 权限说明

### `individual` 个人版

- **管理员**：全部权限，直接设置法律/道德评分（即最终评分）
- **查看员**：查看与录入，供局域网内他人查看使用

### `collective` 集体版

- **管理员**：最高权限，查看评审记录并负责证据最终审核
- **编辑员**：负责对证据提交评审（评分+意见），参与评分
- **查看员**：最低权限，查看与录入

## 实体字段

- 昵称
- 真名
- 类型（个人/组织/团体/地域/事物）
- 涉及范围
- 领域细分
- 描述

## 证据字段

- 严重程度（轻微/中等/严重/极严重）
- 法律评分
- 道德评分
- 来源（可选）
- 标签
- 描述
- 证据文件

## 支持的证据文件类型

- 网址：URL
- 图片：jpeg, png, gif, bmp
- 文档：pdf, doc, docx, xls, xlsx, txt, html
- 音频：mp3, wav
- 视频：mp4, avi, mov

## 开发说明

### 配置文件

[config/settings.py](file:///config/settings.py) 包含系统核心配置：

- `PRODUCT_NAME`：产品标识（individual / collective），决定数据库文件名
- 数据库路径、文件存储路径
- `INDIVIDUAL_DB_PREFIX`：individual 方向数据库命名前缀（多数据库识别依据）
- `ACCOUNTS_DB_PATH`：全局账户库路径
- `DATABASE_CONFIG_PATH` / `RECYCLE_BIN_DIR`：上次使用库的记录位置、删除库回收站
- 支持的文件类型
- 用户角色定义（两版本角色集不同）
- 风险等级定义
- 实体类型定义
- 行业分类定义

### 数据模型

核心模型包括：

- `Entity` - 实体
- `Evidence` - 证据（含 `calculate_comprehensive_score()` 综合评分）
- `User` - 用户
- `Review` - 审核记录（仅 collective 分支）
