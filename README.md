# Risk_Alert_IMS - 风险警示信息管理系统

致力于收录具有劣迹和黑历史的个人、组织、团体、地域、事物等内容的管理系统。

## 功能特性

- **实体管理**：管理各类实体（个人、组织、团体、地域、事物）
- **证据管理**：支持多种证据类型（图片、文档、音视频、URL等）
- **风险评估**：法律评分、道德评分、严重程度评估
- **审核流程**：待审核 → 正常 → 已归档的证据状态流转
- **用户权限**：三级权限体系（管理员、编辑员、查看员）
- **数据查询**：支持按实体类型、领域、严重程度等多维度筛选

## 技术栈

- **语言**：Python 3.10+
- **GUI框架**：Tkinter
- **数据库**：SQLite
- **文件存储**：本地文件系统

## 项目结构

```
Risk_Alert_IMS/
├── config/              # 配置文件
│   └── settings.py      # 系统配置
├── data/                # 数据库文件
│   └── risk_alert.db    # SQLite数据库
├── models/              # 数据模型
│   ├── entity.py        # 实体模型
│   ├── evidence.py      # 证据模型
│   ├── user.py          # 用户模型
│   ├── baseline.py      # 基线模型
│   └── review.py        # 审核模型
├── repositories/        # 数据访问层
│   ├── entity_repo.py   # 实体数据访问
│   ├── evidence_repo.py # 证据数据访问
│   ├── user_repo.py     # 用户数据访问
│   └── ...
├── services/            # 业务逻辑层
│   ├── auth_service.py  # 认证服务
│   ├── entity_service.py # 实体服务
│   ├── evidence_service.py # 证据服务
│   ├── risk_calculator.py # 风险计算
│   └── ...
├── ui/                  # 用户界面
│   ├── auth_window.py   # 登录窗口
│   └── main_window.py   # 主窗口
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

### 安装与运行

```bash
# 克隆仓库
git clone https://gitee.com/akdcoiqndoicjx/risk-alert-ims.git
cd risk-alert-ims

# 运行程序
python main.py
```

### 默认账号

| 角色 | 用户名 | 密码 |
|------|--------|------|
| 管理员 | admin | admin123 |
| 编辑员 | editor | editor123 |
| 查看员 | viewer | viewer123 |

## 权限说明

- **管理员**：最高权限，负责证据信息的最终审核
- **编辑员**：次高权限，负责评审证据信息
- **查看员**：最低权限，负责查看证据信息，可上传实体和证据信息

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

- 图片：jpeg, png, gif, bmp
- 文档：pdf, doc, docx, xls, xlsx, txt, html
- 音频：mp3, wav
- 视频：mp4, avi, mov

## 开发说明

### 配置文件

[config/settings.py](file:///config/settings.py) 包含系统核心配置：

- 数据库路径
- 文件存储路径
- 支持的文件类型
- 用户角色定义
- 风险等级定义
- 实体类型定义
- 行业分类定义

### 数据模型

核心模型包括：

- `Entity` - 实体
- `Evidence` - 证据
- `User` - 用户
- `Baseline` - 基线
- `Review` - 审核记录

## License

MIT License