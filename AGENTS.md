# AGENTS.md - RiskAlertIMS 项目工作约定

## 项目简介

风险警示信息管理系统（个人版 individual）：Python 3.10+ / Tkinter / SQLite，分层结构为 models → repositories → services → ui，入口 `main.py`。

## 必守约定

- 所有项目记忆文档（设计记录、决策日志、README 更新等）必须使用中文编写；git commit 提交信息必须全部使用中文。
- 动手前先阅读 `PROJECT_MEMORY.md`，遵循既有架构决策与教训；以认真查询为荣、以复用现有为荣，禁止臆想业务或创造接口。
- 仅开发 individual 方向；collective 分支内容一律不动。
- 数据删除优先使用程序内回收站（`data/recycle_bin/`）或软删除；确属临时测试文件且不影响正式文件时可直接彻底删除。
- 接到不明确的任务时，先汇总所有不明确的业务点向用户提问，澄清后再执行。

## 常用命令

- 单元测试：`python tests/test_core.py`（代码改动后必须全部通过）
- 打包发布：参照 README「打包发布」章节，PyInstaller onedir 产物位于 `dist/RiskAlertIMS/Main/`，数据在 `Internal/`；升级只替换 Main，Internal 永不触碰。

## 架构速览

- 路径锚点：`config/settings.py` 的 `DATA_ROOT`——源码运行指向项目根目录，exe 运行指向 Main 同级 `Internal/`。
- 全局账户库：`data/accounts.db`（默认种子管理员 `admin` / `123456`，与风险数据库解耦）。
- 多数据库：`data/risk_alert_individual*.db`，当前活动库由 `services/database_manager.py` 管理，各 Repository 默认绑定活动库。
- 风险评级：综合评分 = (法律评分 + 道德评分) / 2 × 严重程度权重，实体评级取最高证据保底。
