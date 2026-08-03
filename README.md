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
| **评审机制** | 无评审流程，管理员直接评分，评分即最终评分 | 编辑员提交评审（法律评分+道德评分+评审意见），管理员审核 |
| **综合评分** | `(法律评分 + 道德评分) / 2` | 加权综合（法律/道德/评审人评分加权汇总） |
| **待评审面板** | 无 | 有（评审菜单 → 待评审面板，集中展示所有待审核证据） |
| **证据状态流转** | 待审核 → 正常 → 已归档（驳回进待定区域可恢复） | 待审核 → 评审 → 审核通过/驳回 → 已归档 |
| **数据库文件** | `data/risk_alert_individual.db` | `data/risk_alert_collective.db` |

两个版本均保留"待定区域"（删除/驳回的证据备份，可恢复或永久删除）。

---

## 功能特性

### 通用特性

- **实体管理**：管理各类实体（个人、组织、团体、地域、事物）
- **证据管理**：支持多种证据类型（图片、文档、音视频、URL等）
- **风险评估**：法律评分、道德评分、严重程度评估
- **数据查询**：支持按实体类型、领域、严重程度等多维度筛选
- **报告导出**：生成实体风险报告

### `individual` 个人版特有

- 角色精简为管理员/查看员，无评审环节
- 管理员在编辑证据时直接填写法律评分与道德评分，保存后即为最终评分
- 综合评分按 `(法律 + 道德) / 2` 计算，单项缺失时按已填项计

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
│   └── settings.py      # 系统配置（含 PRODUCT_NAME 产品标识、数据库路径）
├── data/                # 数据库文件（按产品名隔离，见"数据库隔离"）
├── models/              # 数据模型
│   ├── entity.py        # 实体模型
│   ├── evidence.py      # 证据模型（含综合评分计算）
│   ├── user.py          # 用户模型
│   └── baseline.py      # 基线模型
│   └── review.py        # 审核模型（仅 collective 分支存在）
├── repositories/        # 数据访问层
│   ├── entity_repo.py   # 实体数据访问
│   ├── evidence_repo.py # 证据数据访问（含待评审证据查询）
│   ├── user_repo.py     # 用户数据访问
│   └── ...
├── services/            # 业务逻辑层
│   ├── auth_service.py  # 认证与权限服务
│   ├── entity_service.py # 实体服务
│   ├── evidence_service.py # 证据服务
│   ├── risk_calculator.py # 风险计算
│   └── review_service.py  # 评审服务（仅 collective 分支存在）
├── ui/                  # 用户界面
│   ├── auth_window.py   # 登录/注册窗口
│   └── main_window.py   # 主窗口（含待评审面板，仅 collective 分支）
├── utils/               # 工具函数
│   └── industry_utils.py # 行业分类工具
├── storage/             # 证据文件存储
├── tests/               # 测试代码
├── main.py              # 程序入口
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

- 个人版 → `data/risk_alert_individual.db`
- 集体版 → `data/risk_alert_collective.db`

该标识在 [config/settings.py](file:///config/settings.py) 中通过 `PRODUCT_NAME` 写死，**与 Git 分支无关**，对外发布后无需任何 Git 环境即可运行。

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
- 来源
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
- `Baseline` - 基线
- `Review` - 审核记录（仅 collective 分支）
