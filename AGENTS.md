# AGENTS.md - RiskAlertIMS 项目工作约定

## 项目简介

风险警示信息管理系统（个人版 individual）：Python 3.10+ / Tkinter / SQLite，分层结构为 models → repositories → services → ui，入口 `main.py`。

## 项目特有约定

- 仅开发 individual 方向；collective 分支内容一律不动。

## 常用命令

- 单元测试：`python tests/test_core.py`（代码改动后必须全部通过）
- 打包发布：参照 README「打包发布」章节，PyInstaller onedir 产物位于 `dist/RiskAlertIMS/Main/`，数据在 `Internal/`；升级只替换 Main，Internal 永不触碰。

## 架构速览

- 路径锚点：`config/settings.py` 的 `DATA_ROOT`——源码运行指向项目根目录，exe 运行指向 Main 同级 `Internal/`。
- 全局账户库：`data/accounts.db`（默认种子管理员 `admin` / `123456`，与风险数据库解耦）。
- 多数据库：`data/risk_alert_individual*.db`，当前活动库由 `services/database_manager.py` 管理，各 Repository 默认绑定活动库。
- 风险评级：综合评分公式与实体评级口径见 `PROJECT_MEMORY.md`「风险评级规则」章节。
