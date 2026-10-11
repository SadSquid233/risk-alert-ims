# 项目记忆：RiskAlertIMS

## 项目开发现状

- 定位：风险警示信息管理系统，Git 双分支双产品——`individual`（个人版，当前主力开发方向）与 `collective`（集体版，非主力，仅做方向性讲解）。
- 技术栈：Python 3.10+ / Tkinter / SQLite / 本地文件存储；分层 models → repositories → services → ui，入口 `main.py`。
- 已完成能力（individual）：多数据库管理（新建/打开/切换/导入/导出/删除/重命名当前库）、全局账户库（与风险库解耦，首次自动种子默认管理员 `admin` / `123456`）、单实例互斥运行、风险评级与文本报告导出、外观主题（跟随系统/浅色/深色）、Main/Internal 打包发布结构、**证据附件管理**（选择/更换/移除附件；附件离开证据时可选移入暂存区、软删除入回收站或硬删除；暂存区可视化查看；存储目录内文件禁止再次导入，附件由程序独占管理）。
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
- 教训：指示与内容矛盾时必须先指出并确认再执行；按字面执行不能凌驾于合理质疑之上。

### PyInstaller 打包与 Tcl/Tk 初始化

- 事件（2026-08-30）：exe 启动报「Can't find a usable init.tcl」；根因是 PyInstaller 运行钩子会在 `import tkinter` **之前**注入 `TCL_LIBRARY`/`TK_LIBRARY`，在 Python 3.14 + conda Tcl 8.6.15 组合下会导致 Tcl 初始化失败；`import tkinter` 之后再注入则正常（顺序敏感，重新赋相同值无效）。
- 教训：`main.py` 已内置兼容处理——导入 tkinter 前先清除这两个环境变量，导入后再按 `sys._MEIPASS` 重新注入；后续升级 Python/Tk 版本时如再次出现 init.tcl 报错，先检查此逻辑。

### 打包产物“Failed to import encodings”：整理目录必须整体移动

- 事件（2026-08-30）：exe 启动报「Failed to import encodings module」，`_internal` 里只剩几个 DLL，`base_library.zip`/`encodings` 等标准库全不见。排查发现 build/work 里的 `base_library.zip` 完整存在，是**打包后手动整理目录时用错方式**——逐文件 move `_internal` 内部内容而非移动整个目录，导致大量标准库丢失（残留仅 DLL 与 .pyd）。
- 教训：PyInstaller onedir 产物在 `dist\RiskAlertIMS\Main\RiskAlertIMS\`，上移得到标准 `Main` 时必须**整体 move** `_internal` 目录与 `exe`（`Move-Item "$src\_internal" -Destination "..."`），**严禁**对 `_internal` 内部逐文件移动；移动目标若已存在先删干净再移。冒烟验证不应只看进程存活（报错弹窗时进程仍活着会误判成功），应同时检查 `Internal\data\app.log` 是否记录「程序启动」。


### ttk.Entry 是 tk.Entry 的子类

- 事件（2026-08-30）：深色主题下切换配色时遍历重绘控件，遇到搜索框（`ttk.Entry`）抛 `unknown option "-bg"` 中断，导致后续控件（分析报告等）未重绘。
- 教训：`ttk.Entry` 继承自 `tk.Entry`，主题遍历必须先用 `isinstance(child, ttk.Widget)` 排除全部 ttk 控件（其配色由 ttk 样式系统管理），再处理 tk 控件；只判断 `tk.Entry` 会误伤。

### Tk 类绑定拦截（禁止拖动类交互）

- 经验：ttk 组件的拖拽/调整由 Tk 类绑定处理（如 PanedWindow 分隔条、Treeview 列分隔线），可在**控件级** `bind` 相同事件并返回 `'break'` 阻止类绑定执行。
- Treeview 列宽还需拦截 `Double-Button-1`，否则双击分隔线仍会自动调宽；新增此类交互一律使用 `lock_treeview_columns()`。

### ttk 主题切换导致布局抖动

- 事件（2026-08-30）：浅色用 `vista`、深色用 `clam` 两个不同 ttk 基础主题并来回 `theme_use`，每次切换都会重排布局产生 UI 抖动；实测两种主题下 `TButton/TCombobox/TNotebook/Treeview/TScrollbar/TRadiobutton` 的默认请求尺寸均不同，且该差异来自主题内部焦点环/边框宽度，无法靠样式 padding 强制收敛。
- 教训：要让主题切换只变色、不变尺寸，必须**浅色/深色共用同一 ttk 基础主题**（本项目统一用 `clam`），颜色差异只通过调色板（`_configure_ttk`）体现；新增外观主题功能时不可为省事在不同模式下切换基础主题。

### PanedWindow 初始宽度特性

- 经验（2026-08-30）：左栏锁定宽度时不能按内容自然宽度（约 398px）硬编码，原 PanedWindow 布局按请求尺寸分配的实际默认宽度约 536px；正确做法是先按原布局权重完成一次真实布局，再记录实际宽度并强制保持（`_locked_left_width` + `<Configure>` 里 `sashpos` 复位）。

### 弹窗改尺寸会闪动：不要切换 resizable

- 事件（2026-09-13）：添加证据面板按需隐藏「已有文件」「文件处理」两行后，选文件时弹窗需要变高，当时用了「`resizable(True)` → `geometry()` → `resizable(False)`」的写法，用户反馈每次选文件都像「销毁旧面板、重建新面板」一样闪动。
- 根因：`resizable(True)` 会打开窗口边框样式 `WS_THICKFRAME`（实测 `GetWindowLongW(GWL_STYLE)` 由 False 变 True），再关掉即样式反复变化，触发整窗含非客户区重绘，观感等同窗口被重建。
- 教训：`geometry()` 在 `resizable(False, False)` 下**同样生效**，改尺寸无需临时解锁；尺寸与居中位置要合并成一次 `geometry` 调用（`ui/theme.py` 的 `centered_geometry()`），避免「先改尺寸、再移动」两次重绘。
- 附带：`update_idletasks()` 会把 Toplevel 映射上屏，构造期间若要测量尺寸，应先 `withdraw()`，等布局与尺寸确定后再 `deiconify()`（本项目登录/主窗口同款做法），否则开窗瞬间也会闪一下。

## 测试约定

- `tests/test_core.py` 通过 monkeypatch `config.settings` 的 DATABASE_PATH / FILE_STORAGE_PATH / ACCOUNTS_DB_PATH / DATA_DIR / STORAGE_DIR / RECYCLE_BIN_DIR / STAGING_DIR / 配置路径隔离到临时文件；**新增数据目录（如暂存区）时必须同步纳入隔离**，否则测试会写进项目真实数据目录；代码改动后必须全量跑通（当前 38 项用例）。

## 待办事项（未决需求）

### 暂存区「恢复关联」功能（未实现，用户尚未确定规则）

- 现状（2026-09-13）：暂存区只支持查看与打开文件（菜单「管理 → 暂存区文件」）。把附件「移入暂存区」时，已在 `Internal/data/staging/index.json` 持久化了原证据关联信息（原文件名、`entity_id` / `entity_name`、`evidence_id`、`evidence_source`、`staged_at`、`size`），这份信息就是为后续恢复准备的，目前没有消费方。
- 待用户确认的口径（确认后再实现）：
  - 恢复目标：按记录的原实体/原证据恢复关联，还是允许「恢复为一条新证据」。
  - 原证据已被删除时：静默忽略、还是恢复成新证据、还是提示后拒绝。
  - 原证据已挂上别的附件时：覆盖、还是拒绝并提示。
  - 跨库场景：暂存时所在库与当前活动库不同时是否允许恢复（证据目录按库隔离）。
  - 恢复后暂存区条目（文件 + `index.json` 记录）如何清理。
- 相关代码：`repositories/file_storage_repo.py`（`move_to_staging` / `list_staging_files` / 暂存区索引）、`services/evidence_service.py`（`get_staging_files`、`_detach_file`）、`ui/main_window.py`（`StagingAreaDialog`、`MainWindow._show_staging_area`）。
