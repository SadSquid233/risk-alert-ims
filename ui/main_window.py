import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from datetime import datetime
from services.entity_service import EntityService
from services.evidence_service import EvidenceService
from services.report_service import ReportService
from services.auth_service import AuthService
from services.database_service import DatabaseService
from services.database_manager import database_manager
from services.risk_calculator import infer_severity
from utils.logger import get_logger
from utils.industry_utils import get_industry_name, truncate_text
from ui.settings_window import AppearanceSettingsDialog
from ui.theme import theme_manager, center_window, centered_geometry
from config.settings import (
    THREAT_LEVELS, SEVERITY_LEVELS, SEVERITY_AUTO, SEVERITY_AUTO_LABEL,
    ENTITY_TYPES, ENTITY_TYPE_HELP,
    EVIDENCE_STATUS, INDUSTRIES, USER_ROLES, DATABASE_PATH,
    FILE_REMOVE_SOFT, FILE_REMOVE_HARD, FILE_REMOVE_STAGING
)

logger = get_logger()


def display_db_name(db_path):
    """用户可见的数据库名：去掉 .db 后缀"""
    name = os.path.basename(db_path)
    return name[:-3] if name.lower().endswith('.db') else name


ELLIPSIS = '······'
ELLIPSIS_LEN = len(ELLIPSIS)


def truncate_filename(name, max_len=20):
    """文件名过长时截断，但保留文件后缀名，中间用省略号。

    例：'a_really_long_name_here.mp4' (超长) → 'a_real······mp4'
    """
    if not name:
        return ''
    name = os.path.basename(name)
    if len(name) <= max_len:
        return name
    _, ext = os.path.splitext(name)
    if not ext or len(ext) >= max_len:
        # 无后缀或后缀过长：直接截断结尾
        return name[:max_len - ELLIPSIS_LEN] + ELLIPSIS
    head_budget = max_len - len(ext) - ELLIPSIS_LEN
    if head_budget < 0:
        head_budget = 0
    return name[:head_budget] + ELLIPSIS + ext



def lock_treeview_columns(tree):
    """禁止通过拖动/双击列分隔线调整 Treeview 列宽，保留正常点击选择。

    ttk.Treeview 的列宽拖动由类绑定在“分隔线”区域启动，这里在控件级
    拦截分隔线上的鼠标操作并返回 break，使类绑定不执行。
    """
    def _block_separator(event):
        try:
            region = tree.identify('region', event.x, event.y)
        except tk.TclError:
            return None
        return 'break' if region == 'separator' else None

    tree.bind('<Button-1>', _block_separator)
    tree.bind('<Double-Button-1>', _block_separator, add='+')
    tree.bind('<Motion>', _block_separator, add='+')


class EntityFilterDialog(tk.Toplevel):
    """实体筛选面板：自由增删筛选条件，按字段过滤实体列表"""

    # 可用筛选字段定义：(字段显示名, 字段key, 输入类型)
    FILTER_FIELDS = {
        '昵称': ('昵称', 'nickname', 'text_mode'),
        '真名': ('真名', 'real_name', 'text_mode'),
        '实体类型': ('实体类型', 'entity_type', 'enum'),
        '涉及范围': ('涉及范围', 'scope', 'enum'),
        '领域细分': ('领域细分', 'scope_detail', 'text_mode'),
        '描述': ('描述', 'description', 'text_mode'),
        '警示级别': ('警示级别', 'threat_level', 'enum'),
    }

    MATCH_MODES = ['完全匹配', '包含匹配', '分词匹配', '正则匹配']

    def __init__(self, parent, on_apply, current_filters=None):
        super().__init__(parent)
        self.title('筛选条件')
        self.geometry('480x400')
        self.resizable(False, False)
        center_window(self, 480, 400)
        self.transient(parent)
        self.grab_set()

        self.on_apply = on_apply  # 应用回调
        self.filter_rows = []     # 存储每行的widget引用
        self._used_fields = set() # 已使用的字段，防重复

        # 标题
        ttk.Label(self, text='筛选条件', font=('微软雅黑', 11, 'bold')).pack(pady=8)

        # 条件列表区域
        list_frame = ttk.Frame(self)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.row_frame = ttk.Frame(list_frame)
        self.row_frame.pack(fill=tk.BOTH, expand=True)

        # 按钮区
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=10, pady=8)

        ttk.Button(btn_frame, text='+ 添加条件', command=self._add_row).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='应用筛选', command=self._apply).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='清除所有', command=self._clear_all).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='取消', command=self.destroy).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='?', width=3, command=self._show_match_mode_help).pack(side=tk.RIGHT, padx=1)

        # 恢复已有条件
        if current_filters:
            self._restore_filters(current_filters)

    def _add_row(self):
        """添加一行筛选条件"""
        if len(self._used_fields) >= len(self.FILTER_FIELDS):
            return

        row_idx = len(self.filter_rows)
        frame = ttk.Frame(self.row_frame)
        frame.pack(fill=tk.X, pady=2)

        # 选择字段的Combobox
        field_var = tk.StringVar()
        available = [(name, f[0]) for name, f in self.FILTER_FIELDS.items() if name not in self._used_fields]
        field_cb = ttk.Combobox(frame, textvariable=field_var, values=[v for _, v in available], width=10, state='readonly')
        field_cb.pack(side=tk.LEFT, padx=3)

        # 匹配模式（仅真名字段） —— 先创建但隐藏
        mode_var = tk.StringVar(value='包含匹配')
        mode_cb = ttk.Combobox(frame, textvariable=mode_var, values=self.MATCH_MODES, width=10, state='readonly')

        # 输入区域容器
        input_container = ttk.Frame(frame)
        input_container.pack(side=tk.LEFT, padx=3, fill=tk.X, expand=True)

        row_data = {
            'frame': frame, 'field_var': field_var, 'input_container': input_container,
            'mode_var': mode_var, 'mode_cb': mode_cb, 'field_cb': field_cb,
            'current_field': None, 'current_type': None,
        }

        # 字段选择回调
        def on_field_change(*args):
            self._on_field_change(row_idx, row_data)

        field_var.trace('w', on_field_change)

        # 删除按钮
        ttk.Button(frame, text='✕', width=3, command=lambda: self._remove_row(row_idx)).pack(side=tk.RIGHT, padx=3)

        self.filter_rows.append(row_data)
        # 默认选中第一个可用字段
        if available:
            field_var.set(available[0][1])

    def _on_field_change(self, row_idx, row_data):
        """字段选择变化时，切换输入控件"""
        display_name = row_data['field_var'].get()
        if not display_name:
            return

        field_key = display_name  # 直接用中文名作 key
        field_def = self.FILTER_FIELDS.get(field_key)
        if not field_def:
            return

        # 清除旧的输入控件
        for w in row_data['input_container'].winfo_children():
            w.destroy()

        # 隐藏模式选择
        row_data['mode_cb'].pack_forget()

        # 更新已使用字段
        if row_data['current_field']:
            self._used_fields.discard(row_data['current_field'])
        self._used_fields.add(field_key)
        row_data['current_field'] = field_key
        row_data['current_type'] = field_def[2]

        if field_def[2] == 'regex':
            # 昵称：正则输入
            entry = ttk.Entry(row_data['input_container'])
            entry.pack(fill=tk.X, expand=True)
            row_data['input_widget'] = entry

        elif field_def[2] == 'text_mode':
            # 真名：文本输入 + 匹配模式选择
            entry = ttk.Entry(row_data['input_container'])
            entry.pack(fill=tk.X, expand=True)
            row_data['mode_cb'].pack(side=tk.LEFT, padx=2)
            row_data['input_widget'] = entry

        elif field_def[2] == 'enum':
            # 枚举：下拉选择
            enum_options = self._get_enum_options(field_def[1])
            cb = ttk.Combobox(row_data['input_container'], values=enum_options, width=15, state='readonly')
            cb.pack(fill=tk.X, expand=True)
            if enum_options:
                cb.set(enum_options[0])
            row_data['input_widget'] = cb

    def _get_enum_options(self, field_key):
        """根据字段获取枚举选项（中文显示名）"""
        if field_key == 'entity_type':
            return list(ENTITY_TYPES.values())
        elif field_key == 'scope':
            return list(INDUSTRIES.values())
        elif field_key == 'threat_level':
            return list(THREAT_LEVELS.values())
        return []

    def _remove_row(self, row_idx):
        """删除一行条件"""
        if row_idx >= len(self.filter_rows):
            return
        row_data = self.filter_rows[row_idx]
        if row_data['current_field']:
            self._used_fields.discard(row_data['current_field'])
        row_data['frame'].destroy()
        self.filter_rows[row_idx] = None

    def _clear_all(self):
        """清除所有条件"""
        for row_data in self.filter_rows:
            if row_data:
                row_data['frame'].destroy()
        self.filter_rows.clear()
        self._used_fields.clear()

    def _show_match_mode_help(self):
        """弹出匹配模式说明窗口"""
        help_win = tk.Toplevel(self)
        help_win.title('匹配模式说明')
        help_win.geometry('420x340')
        help_win.resizable(False, False)
        center_window(help_win, 420, 340)
        help_win.transient(self)

        text = tk.Text(help_win, wrap=tk.WORD, padx=12, pady=12, font=('微软雅黑', 9))
        text.pack(fill=tk.BOTH, expand=True)

        content = (
            '【完全匹配】\n'
            '  输入内容与字段值完全相等才匹配。\n'
            '  例：输入"张三" → 仅匹配字段值为"张三"的记录，\n'
            '  不会匹配"张三丰"、"张三三"。\n\n'
            '【包含匹配】\n'
            '  字段值中包含输入内容即匹配。\n'
            '  例：输入"张" → 匹配"张三"、"张伟"、"小张"。\n'
            '  输入"音乐" → 匹配"数字音乐"、"流行音乐"。\n\n'
            '【分词匹配】\n'
            '  输入内容按空格拆分成多个词，\n'
            '  所有词都必须同时在字段值中出现才匹配（AND逻辑）。\n'
            '  例：输入"音乐 数字" → 匹配"数字音乐产业"，\n'
            '  但不匹配"音乐产业"（缺少"数字"）。\n\n'
            '【正则匹配】\n'
            '  输入Python正则表达式，匹配字段值。\n'
            '  例：输入"张.\\{0,2\\}" → 匹配"张三丰"、"张三"，\n'
            '  但不匹配"张"（"."要求至少有一个字符）。\n'
            '  输入"^(王|李)" → 匹配以"王"或"李"开头的名称。'
        )
        text.insert(tk.END, content)
        text.config(state=tk.DISABLED)

        ttk.Button(help_win, text='关闭', command=help_win.destroy).pack(pady=5)

    def _apply(self):
        """收集所有条件并回调"""
        filters = {}
        for row_data in self.filter_rows:
            if row_data is None or row_data['current_field'] is None:
                continue
            field_def = self.FILTER_FIELDS[row_data['current_field']]
            field_key = field_def[1]

            if field_def[2] == 'text_mode':
                val = self._get_input_value(row_data.get('input_widget'))
                if val:
                    mode = row_data['mode_var'].get()
                    mode_map = {'完全匹配': 'exact', '包含匹配': 'contains', '分词匹配': 'token', '正则匹配': 'regex'}
                    filters[field_key] = val
                    filters[field_key + '_mode'] = mode_map.get(mode, 'contains')

            elif field_def[2] == 'enum':
                val = self._get_input_value(row_data.get('input_widget'))
                if val:
                    # 将中文显示名转回英文key
                    reverse_map = self._get_reverse_map(field_key)
                    filters[field_key] = reverse_map.get(val, val)

        self.on_apply(filters)
        self.destroy()

    def _get_input_value(self, widget):
        """安全获取输入控件值"""
        if widget is None:
            return None
        try:
            val = widget.get().strip()
            return val if val else None
        except Exception:
            return None

    def _get_reverse_map(self, field_key):
        """中文显示名 → 英文key 的反向映射"""
        if field_key == 'entity_type':
            return {v: k for k, v in ENTITY_TYPES.items()}
        elif field_key == 'scope':
            return {v: k for k, v in INDUSTRIES.items()}
        elif field_key == 'threat_level':
            return {v: k for k, v in THREAT_LEVELS.items()}
        return {}

    def _restore_filters(self, filters):
        """恢复已保存的筛选条件"""
        mode_map = {'exact': '完全匹配', 'contains': '包含匹配', 'token': '分词匹配', 'regex': '正则匹配'}

        # nickname
        if filters.get('nickname'):
            self._restore_row('昵称', filters['nickname'], mode_map.get(filters.get('nickname_mode'), '包含匹配'))

        # real_name
        if filters.get('real_name'):
            self._restore_row('真名', filters['real_name'], mode_map.get(filters.get('real_name_mode'), '包含匹配'))

        # entity_type
        if filters.get('entity_type'):
            display = ENTITY_TYPES.get(filters['entity_type'], filters['entity_type'])
            self._restore_row('实体类型', display)

        # scope
        if filters.get('scope'):
            display = INDUSTRIES.get(filters['scope'], filters['scope'])
            self._restore_row('涉及范围', display)

        # scope_detail
        if filters.get('scope_detail'):
            self._restore_row('领域细分', filters['scope_detail'], mode_map.get(filters.get('scope_detail_mode'), '包含匹配'))

        # description
        if filters.get('description'):
            self._restore_row('描述', filters['description'], mode_map.get(filters.get('description_mode'), '包含匹配'))

        # threat_level
        if filters.get('threat_level'):
            display = THREAT_LEVELS.get(filters['threat_level'], filters['threat_level'])
            self._restore_row('警示级别', display)

    def _restore_row(self, field_name, value, mode=None):
        """恢复一行已保存的条件"""
        if field_name not in self.FILTER_FIELDS:
            return
        self._add_row()
        row_data = self.filter_rows[-1]
        row_data['field_var'].set(field_name)
        # 等待Combobox绑定生效后设置值
        self.after(50, lambda: self._set_restore_value(row_data, value, mode))

    def _set_restore_value(self, row_data, value, mode):
        """设置恢复行的输入值"""
        widget = row_data.get('input_widget')
        if widget:
            try:
                widget.delete(0, tk.END)
                widget.insert(0, value)
            except Exception:
                pass
        if mode and row_data.get('mode_var'):
            row_data['mode_var'].set(mode)


class DatabaseDeleteDialog(tk.Toplevel):
    """选择要移入回收站的数据库"""

    def __init__(self, parent, databases):
        super().__init__(parent)
        self.databases = databases
        self.selected_path = None

        self.title('删除数据库')
        self.geometry('360x320')
        self.resizable(False, False)
        center_window(self, 360, 320)
        self.transient(parent)
        self.grab_set()

        ttk.Label(self, text='选择要移入回收站的数据库：').pack(pady=8)
        self.listbox = tk.Listbox(self, height=10)
        for db_path in databases:
            self.listbox.insert(tk.END, display_db_name(db_path))
        self.listbox.pack(fill=tk.BOTH, expand=True, padx=10)

        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=8)
        ttk.Button(btn_frame, text='删除', command=self._confirm).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='取消', command=self.destroy).pack(side=tk.LEFT, padx=5)

    def _confirm(self):
        selection = self.listbox.curselection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个数据库')
            return
        self.selected_path = self.databases[selection[0]]
        self.destroy()


class ImportChoiceDialog(tk.Toplevel):
    """导入方式选择：并入当前库 / 作为新库加入"""

    def __init__(self, parent, preview_msg):
        super().__init__(parent)
        self.choice = None

        self.title('选择导入方式')
        self.geometry('480x340')
        self.resizable(False, False)
        center_window(self, 480, 340)
        self.transient(parent)
        self.grab_set()

        ttk.Label(self, text='请选择导入方式：', font=('', 11, 'bold')).pack(pady=(12, 4))
        ttk.Label(self, text=preview_msg, justify=tk.LEFT).pack(padx=20, pady=4)

        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=12)
        ttk.Button(btn_frame, text='并入当前数据库', command=lambda: self._choose('merge')).pack(fill=tk.X, padx=40, pady=2)
        ttk.Button(btn_frame, text='作为新库加入列表', command=lambda: self._choose('add')).pack(fill=tk.X, padx=40, pady=2)

        ttk.Label(self,
                  text='并入：按昵称/真名查重，重复证据记入重复证据记录表；\n作为新库加入：复制入库且不覆盖任何现有库，导入后可选择切换为活动库',
                  justify=tk.LEFT, foreground='gray').pack(padx=20, pady=4)

    def _choose(self, choice):
        self.choice = choice
        self.destroy()


class MainWindow:
    def __init__(self, root, user, on_logout=None):
        self.root = root
        self.user = user
        self.on_logout = on_logout  # 退出登录回调函数
        self.auth_service = AuthService()
        self.entity_service = EntityService()
        self.evidence_service = EvidenceService()
        self.report_service = ReportService()
        self.database_service = DatabaseService()
        self.permissions = self.auth_service.get_user_permissions(user.role)
        self.current_filters = {}  # 当前生效的筛选条件
        self.current_entity_id = None  # 当前选中的实体

        self.root.title(f'风险警示信息管理系统 - {user.username}')
        self.root.geometry('1200x800')

        self._create_widgets()
        self._load_entities()

        # 布局完成后延迟居中并显示：主窗口可能由登录窗口切换而来（root 已显示），
        # 需等 _create_widgets 内 root.update() 完成布局后再定位，否则会被重排后覆盖。
        # 居中完成后恢复显示，使窗口直接以居中位置出现，避免切换时画面闪动。
        self.root.update_idletasks()
        self.root.after(0, lambda: self._center_and_show_main())

    def _center_and_show_main(self):
        center_window(self.root, 1200, 800)
        self.root.deiconify()
        self.root.lift()
        # 窗口显示后完成真实布局，此时再测量并锁定左栏宽度（隐藏时 winfo_width 会误报为 1）
        self.root.update_idletasks()
        self.root.update()
        self._locked_left_width = self._left_frame.winfo_width()
        self._lock_left_width(None)

    def _create_widgets(self):
        menubar = tk.Menu(self.root)

        manage_menu = tk.Menu(menubar, tearoff=0)
        if self.permissions['manage_users']:
            manage_menu.add_command(label='用户管理', command=self._show_user_management)
        if self.permissions['approve_evidence']:
            manage_menu.add_separator()
            manage_menu.add_command(label='待定区域', command=self._show_rejected_panel)
            manage_menu.add_command(label='暂存区文件', command=self._show_staging_area)
        menubar.add_cascade(label='管理', menu=manage_menu)

        # 数据库菜单（多数据库管理）：基础操作区块 + 导入/导出子菜单 + 切换数据库
        db_menu = tk.Menu(menubar, tearoff=0)
        db_menu.add_command(label='新建数据库…', command=self._create_database)
        db_menu.add_command(label='打开数据库…', command=self._open_database)
        db_menu.add_command(label='重命名当前数据库…', command=self._rename_database)
        db_menu.add_command(label='删除数据库…', command=self._delete_database)
        db_menu.add_separator()
        # 导入/导出 直接平级放置，位于删除之后、切换数据库之前
        db_menu.add_command(label='导入数据库…', command=self._import_database)
        db_menu.add_command(label='导出当前数据库…', command=self._export_database)
        db_menu.add_separator()
        self.switch_menu = tk.Menu(db_menu, tearoff=0)
        db_menu.add_cascade(label='切换数据库', menu=self.switch_menu)
        menubar.add_cascade(label='数据库', menu=db_menu)

        # 设置菜单：外观主题（跟随系统/浅色/深色）
        settings_menu = tk.Menu(menubar, tearoff=0)
        settings_menu.add_command(label='外观设置…', command=self._show_appearance_settings)
        menubar.add_cascade(label='设置', menu=settings_menu)

        # 登记菜单，随主题切换同步刷新配色
        for menu in (menubar, manage_menu, db_menu, self.switch_menu, settings_menu):
            theme_manager.register_menu(menu)
        self._refresh_db_menu()

        self.root.config(menu=menubar)

        toolbar = ttk.Frame(self.root)
        toolbar.pack(fill=tk.X, padx=10, pady=5)

        self.search_entry = ttk.Entry(toolbar, width=50)
        self.search_entry.pack(side=tk.LEFT, padx=5)
        self.search_button = ttk.Button(toolbar, text='搜索', command=self._search_entities)
        self.search_button.pack(side=tk.LEFT, padx=5)
        self.refresh_button = ttk.Button(toolbar, text='刷新', command=self._load_entities)
        self.refresh_button.pack(side=tk.LEFT, padx=5)

        # 底部状态栏：左侧用户信息 + 数据库名称 + 退出登录按钮
        status_frame = ttk.Frame(self.root)
        status_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=5)

        self.status_bar = ttk.Label(status_frame, text='', anchor=tk.W)
        self.status_bar.pack(side=tk.LEFT)
        self._update_status_bar()

        self.logout_button = ttk.Button(status_frame, text='退出登录', command=self._logout)
        self.logout_button.pack(side=tk.LEFT, padx=10)

        main_content = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_content.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.main_content = main_content

        left_frame = ttk.Frame(main_content, width=300)
        right_frame = ttk.Frame(main_content, width=900)

        main_content.add(left_frame, weight=1)
        main_content.add(right_frame, weight=3)

        self._create_entity_list(left_frame)
        self._create_detail_panel(right_frame)
        # 锁定左栏宽度：窗口可能处于隐藏（withdraw）状态，需等 deiconify 后完成真实布局再测量，
        # 否则 winfo_width 返回 1（未映射）导致左栏被压没。测量与锁定延后到 _center_and_show_main。
        self._left_frame = left_frame
        self._locked_left_width = None
        main_content.bind('<Button-1>', self._block_left_sash_drag)
        main_content.bind('<Motion>', self._block_left_sash_drag)
        main_content.bind('<Configure>', self._lock_left_width)

    def _block_left_sash_drag(self, event):
        """拦截分隔条上的鼠标操作，禁止拖动调整左栏宽度"""
        try:
            sash_x = self.main_content.sashpos(0)
        except tk.TclError:
            return None
        if abs(event.x - sash_x) < 6:
            return 'break'
        return None

    def _lock_left_width(self, event):
        """窗口缩放时保持左栏默认宽度不变，剩余空间由右栏吸收"""
        if self._locked_left_width is None:
            return
        try:
            self.main_content.sashpos(0, self._locked_left_width)
        except tk.TclError:
            pass

    def _create_entity_list(self, parent):
        ttk.Label(parent, text='实体列表').pack(pady=5)

        # 使用多选模式，支持 Ctrl+点击 和 Shift+点击 进行多选
        self.entity_tree = ttk.Treeview(
            parent,
            columns=('nickname', 'type', 'scope', 'threat'),
            show='headings',
            selectmode='extended'
        )
        self.entity_tree.heading('nickname', text='昵称')
        self.entity_tree.heading('type', text='类型')
        self.entity_tree.heading('scope', text='涉及范围')
        self.entity_tree.heading('threat', text='警示级别')

        self.entity_tree.column('nickname', width=100, anchor=tk.CENTER)
        self.entity_tree.column('type', width=60, anchor=tk.CENTER)
        self.entity_tree.column('scope', width=80, anchor=tk.CENTER)
        self.entity_tree.column('threat', width=60, anchor=tk.CENTER)

        self.entity_tree.pack(fill=tk.BOTH, expand=True, padx=5)

        self.entity_tree.bind('<<TreeviewSelect>>', self._on_entity_select)
        lock_treeview_columns(self.entity_tree)

        # 实体列表底部按钮区：新建 / 编辑 / 删除
        entity_btn_frame = ttk.Frame(parent)
        entity_btn_frame.pack(fill=tk.X, padx=5, pady=5)

        if self.permissions['create_entity']:
            self.add_entity_button = ttk.Button(entity_btn_frame, text='新建实体', command=self._show_create_entity_dialog)
            self.add_entity_button.pack(side=tk.LEFT, padx=5)

        if self.permissions['edit_entity']:
            self.edit_entity_button = ttk.Button(entity_btn_frame, text='编辑实体', command=self._show_edit_entity_dialog)
            self.edit_entity_button.pack(side=tk.LEFT, padx=5)

        if self.permissions['delete_entity']:
            self.delete_entity_button = ttk.Button(entity_btn_frame, text='删除实体', command=self._delete_entity)
            self.delete_entity_button.pack(side=tk.RIGHT, padx=5)

        self.filter_button = ttk.Button(entity_btn_frame, text='筛选实体', command=self._show_filter_dialog)
        self.filter_button.pack(side=tk.RIGHT, padx=5)

    def _create_detail_panel(self, parent):
        notebook = ttk.Notebook(parent)
        notebook.pack(fill=tk.BOTH, expand=True)
        self.detail_notebook = notebook

        self.entity_detail_frame = ttk.Frame(notebook)
        self.evidence_list_frame = ttk.Frame(notebook)
        self.report_frame = ttk.Frame(notebook)

        notebook.add(self.entity_detail_frame, text='实体详情')
        notebook.add(self.evidence_list_frame, text='证据列表')
        notebook.add(self.report_frame, text='分析报告')

        self._create_entity_detail_widgets()
        self._create_evidence_list_widgets()
        self._create_report_widgets()
        self._create_detail_placeholder(parent)
        # 初始未选中实体：隐藏页签，显示空面板提示
        self._show_detail_placeholder()

    def _create_detail_placeholder(self, parent):
        """未选择实体时的空面板：明显文字提示，页签整体隐藏"""
        self.placeholder_frame = ttk.Frame(parent)
        ttk.Label(
            self.placeholder_frame,
            text='未选择实体\n\n请先在左侧列表中选择实体，\n再查看其详情、证据与分析报告',
            font=('微软雅黑', 12),
            foreground='gray',
            justify=tk.CENTER,
        ).pack(expand=True)

    def _show_detail_placeholder(self):
        """隐藏详情页签组，显示未选择实体的空面板"""
        if hasattr(self, 'detail_notebook'):
            self.detail_notebook.pack_forget()
        if hasattr(self, 'placeholder_frame'):
            self.placeholder_frame.pack(fill=tk.BOTH, expand=True)

    def _show_detail_panels(self):
        """选中实体后：隐藏空面板，恢复页签组并默认切到「实体详情」"""
        if hasattr(self, 'placeholder_frame'):
            self.placeholder_frame.pack_forget()
        if hasattr(self, 'detail_notebook'):
            self.detail_notebook.pack(fill=tk.BOTH, expand=True)
            self.detail_notebook.select(self.entity_detail_frame)

    def _create_entity_detail_widgets(self):
        form_frame = ttk.Frame(self.entity_detail_frame)
        form_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        fields = [
            ('昵称', 'nickname'),
            ('真名', 'real_name'),
            ('类型', 'entity_type'),
            ('涉及范围', 'scope'),
            ('领域细分', 'scope_detail'),
            ('警示级别', 'threat_level'),
            ('描述', 'description')
        ]

        self.entity_labels = {}
        for i, (label_text, field_name) in enumerate(fields):
            ttk.Label(form_frame, text=f'{label_text}：', width=10, anchor='w').grid(row=i, column=0, sticky='w', pady=3, padx=(0, 5))
            if field_name == 'description':
                lbl = ttk.Label(form_frame, text='', wraplength=450, justify=tk.LEFT, anchor='w')
            else:
                lbl = ttk.Label(form_frame, text='', anchor='w')
            lbl.grid(row=i, column=1, sticky='w', pady=3)
            self.entity_labels[field_name] = lbl

        form_frame.grid_columnconfigure(1, weight=1)

        btn_frame = ttk.Frame(self.entity_detail_frame)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)

        if self.permissions['create_evidence']:
            self.add_evidence_button = ttk.Button(btn_frame, text='添加证据', command=self._show_create_evidence_dialog)
            self.add_evidence_button.pack(side=tk.RIGHT, padx=5)

    def _create_evidence_list_widgets(self):
        toolbar = ttk.Frame(self.evidence_list_frame)
        toolbar.pack(fill=tk.X, padx=10, pady=5)

        if self.permissions['create_evidence']:
            ttk.Button(toolbar, text='添加证据', command=self._show_create_evidence_dialog).pack(side=tk.RIGHT, padx=5)

        self.evidence_tree = ttk.Treeview(self.evidence_list_frame, columns=('severity', 'source', 'collected'), show='headings')
        self.evidence_tree.heading('severity', text='严重程度')
        self.evidence_tree.heading('source', text='来源')
        self.evidence_tree.heading('collected', text='收录时间')

        self.evidence_tree.column('severity', width=80, anchor=tk.CENTER)
        self.evidence_tree.column('source', width=200, anchor=tk.CENTER)
        self.evidence_tree.column('collected', width=120, anchor=tk.CENTER)

        self.evidence_tree.pack(fill=tk.BOTH, expand=True, padx=10)

        # 单击只选中行，双击才打开证据详情查看
        self.evidence_tree.bind('<Double-1>', self._on_evidence_select)
        lock_treeview_columns(self.evidence_tree)

        btn_frame = ttk.Frame(self.evidence_list_frame)
        btn_frame.pack(fill=tk.X, padx=10, pady=5)

        if self.permissions['edit_evidence']:
            ttk.Button(btn_frame, text='编辑证据', command=self._show_edit_evidence_dialog).pack(side=tk.LEFT, padx=5)

        if self.permissions['delete_evidence']:
            ttk.Button(btn_frame, text='删除证据', command=self._delete_evidence).pack(side=tk.LEFT, padx=5)

        # individual 无审核环节：上传证据默认直接审核通过（approved），无「审核通过」按钮；
        # 「审核驳回」仍保留，用于将证据移入待定区域作为备份（可恢复）。

        if self.permissions['approve_evidence']:
            ttk.Button(btn_frame, text='审核驳回', command=self._reject_evidence).pack(side=tk.LEFT, padx=5)

        if self.permissions['export_report']:
            ttk.Button(btn_frame, text='导出证据报告', command=self._export_evidence_report).pack(side=tk.RIGHT, padx=5)

    def _create_report_widgets(self):
        toolbar = ttk.Frame(self.report_frame)
        toolbar.pack(fill=tk.X, padx=10, pady=5)

        if self.permissions['export_report']:
            ttk.Button(toolbar, text='导出报告', command=self._export_entity_report).pack(side=tk.RIGHT, padx=5)

        self.report_text = tk.Text(self.report_frame, wrap=tk.WORD, font=('Consolas', 10))
        self.report_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        scrollbar = ttk.Scrollbar(self.report_frame, orient=tk.VERTICAL, command=self.report_text.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.report_text.configure(yscrollcommand=scrollbar.set)

    def _logout(self):
        # 退出登录：确认后回调App类重新显示登录窗口
        if messagebox.askyesno('确认', '确定要退出登录吗？'):
            if self.on_logout:
                self.on_logout()

    def _show_appearance_settings(self):
        """打开外观设置窗口（主题配色：跟随系统/浅色/深色）"""
        AppearanceSettingsDialog(self.root)

    def _export_database(self):
        """导出当前数据库及证据文件为 zip 压缩包"""
        # 输入自定义名称
        default_name = f'export_{datetime.now().strftime("%Y%m%d_%H%M%S")}'
        custom_name = simpledialog.askstring(
            '导出数据库',
            '请输入导出名称（将作为压缩包名和数据库文件名）：',
            initialvalue=default_name,
            parent=self.root
        )
        if not custom_name:
            return

        # 清理名称中的非法字符
        custom_name = ''.join(c for c in custom_name if c not in r'\/:*?"<>|')

        # 选择保存路径
        file_path = filedialog.asksaveasfilename(
            title='导出数据库压缩包',
            defaultextension='.zip',
            filetypes=[('ZIP 压缩包', '*.zip'), ('所有文件', '*.*')],
            initialfile=f'{custom_name}.zip'
        )
        if not file_path:
            return

        try:
            self.database_service.export_database(file_path, custom_name)
            messagebox.showinfo('成功', f'数据库及证据文件已导出到:\n{file_path}')
        except Exception as e:
            messagebox.showerror('导出失败', f'导出时出错:\n{str(e)}')

    def _import_database(self):
        """导入数据库：可选择并入当前库，或作为新库加入（导入后可选切换为活动库）"""
        file_path = filedialog.askopenfilename(
            title='选择要导入的数据库压缩包',
            filetypes=[('ZIP 压缩包', '*.zip'), ('所有文件', '*.*')]
        )
        if not file_path:
            return

        try:
            preview = self.database_service.preview_import(file_path)
        except Exception as e:
            messagebox.showerror('无法导入', f'文件校验失败:\n{str(e)}')
            return

        preview_msg = (
            f'数据库文件：{preview["db_filename"]}\n'
            f'实体数量：{preview["entity_count"]} 个\n'
            f'证据数量：{preview["evidence_count"]} 条\n'
            f'证据文件：{preview["file_count"]} 份'
        )

        dialog = ImportChoiceDialog(self.root, preview_msg)
        self.root.wait_window(dialog)
        choice = dialog.choice
        if not choice:
            return

        try:
            if choice == 'merge':
                if not messagebox.askyesno(
                        '确认并入',
                        '将把该数据库的数据并入当前活动数据库：\n\n'
                        '· 实体按「昵称+类型+领域」或「真名」查重，已存在的实体将跳过，其证据并入同名实体\n'
                        '· 重复证据仍会并入，并记录到「重复证据记录表」供后期处理\n'
                        '· 被驳回的证据一并并入\n\n确定继续吗？'):
                    return
                result = self.database_service.merge_import(file_path)
                self._rebind_services()
                self._reload_after_db_change(None)
                self._show_merge_result(result)
            else:  # add（作为新库加入）
                new_db = self.database_service.import_database_as_new(file_path)
                new_name = display_db_name(new_db)
                if messagebox.askyesno(
                        '切换数据库',
                        f'数据库已导入为新库：{new_name}\n\n'
                        '是否立即切换到该数据库？\n'
                        '（原活动数据库会保留，可随时在「数据库」菜单中切换回来）',
                        default=messagebox.YES):
                    database_manager.switch_to(new_db)
                    self._rebind_services()
                    self._reload_after_db_change(f'数据库已导入并切换为新库：{new_name}')
                else:
                    messagebox.showinfo('导入完成', f'数据库已导入为新库（未切换）：{new_name}')
        except Exception as e:
            messagebox.showerror('导入失败', f'导入时出错:\n{str(e)}')

    def _show_merge_result(self, result):
        """显示并入结果（含已存在实体的完整名单）"""
        names = result['skipped_entity_names']
        text = (
            f'并入来源：{result["imported_from"]}\n'
            f'新导入实体：{result["imported_entity_count"]} 个\n'
            f'导入证据：{result["imported_evidence_count"]} 条\n'
            f'重复证据：{result["duplicate_evidence_count"]} 条（已记录至重复证据记录表）\n'
            f'导入历史重复记录：{result.get("imported_duplicate_count", 0)} 条\n'
            f'导入被驳回证据：{result["imported_rejected_count"]} 条\n\n'
        )
        if names:
            text += f'已存在而跳过的实体（{len(names)} 个）：\n'
            text += '\n'.join(f'- {name}' for name in names)
        else:
            text += '无重复实体。'

        win = tk.Toplevel(self.root)
        win.title('并入结果')
        win.geometry('500x420')
        center_window(win, 500, 420)
        win.transient(self.root)
        txt = tk.Text(win, wrap=tk.WORD)
        txt.insert(tk.END, text)
        txt.config(state=tk.DISABLED)
        txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        ttk.Button(win, text='关闭', command=win.destroy).pack(pady=6)

    def _create_database(self):
        """新建空数据库并切换到新库"""
        name = simpledialog.askstring('新建数据库', '请输入新数据库名称：', parent=self.root)
        if not name:
            return
        try:
            db_path = database_manager.create_database(name)
        except ValueError as e:
            messagebox.showerror('新建失败', str(e))
            return
        database_manager.switch_to(db_path)
        self._rebind_services()
        self._reload_after_db_change(f'数据库创建成功，已切换到：{display_db_name(db_path)}')

    def _open_database(self):
        """打开外部 .db：复制进数据目录统一管理后切换"""
        file_path = filedialog.askopenfilename(
            title='选择要打开的数据库文件',
            filetypes=[('SQLite 数据库', '*.db'), ('所有文件', '*.*')]
        )
        if not file_path:
            return
        try:
            db_path = database_manager.open_external_database(file_path)
        except Exception as e:
            messagebox.showerror('打开失败', str(e))
            return
        database_manager.switch_to(db_path)
        self._rebind_services()
        self._reload_after_db_change(f'已打开数据库：{display_db_name(db_path)}')

    def _rename_database(self):
        """重命名当前活动数据库：库文件与证据目录同步改名，保持活动状态"""
        db_path = database_manager.get_active_db_path()
        if os.path.normpath(db_path) == os.path.normpath(DATABASE_PATH):
            messagebox.showwarning('提示', '默认数据库不可重命名')
            return

        new_name = simpledialog.askstring(
            '重命名当前数据库',
            f'当前数据库：{display_db_name(db_path)}\n\n请输入新数据库名称：',
            parent=self.root)
        if not new_name:
            return

        try:
            new_path = database_manager.rename_database(db_path, new_name)
        except ValueError as e:
            messagebox.showerror('重命名失败', str(e))
            return
        self._rebind_services()
        self._reload_after_db_change(f'数据库已重命名：{display_db_name(new_path)}')

    def _switch_database(self, db_path):
        """切换活动数据库（全局账户系统，切换无需重新登录）"""
        try:
            database_manager.switch_to(db_path)
        except ValueError as e:
            messagebox.showerror('切换失败', str(e))
            return
        self._rebind_services()
        self._reload_after_db_change(f'已切换到数据库：{display_db_name(db_path)}')

    def _delete_database(self):
        """删除数据库：移入程序内回收站（可恢复）；默认库不可删除"""
        deletable = [
            p for p in database_manager.list_databases()
            if os.path.normpath(p) != os.path.normpath(DATABASE_PATH)
        ]
        if not deletable:
            messagebox.showwarning('提示', '当前仅有默认数据库，无法删除')
            return

        dialog = DatabaseDeleteDialog(self.root, deletable)
        self.root.wait_window(dialog)
        db_path = dialog.selected_path
        if not db_path:
            return

        if not messagebox.askyesno(
                '确认删除',
                f'确定要将数据库「{display_db_name(db_path)}」及其证据文件移入回收站吗？\n（可从回收站恢复）'):
            return

        try:
            database_manager.delete_database(db_path)
        except Exception as e:
            messagebox.showerror('删除失败', str(e))
            return
        self._rebind_services()
        self._reload_after_db_change(f'数据库已移入回收站：{display_db_name(db_path)}')

    def _refresh_db_menu(self):
        """重建“切换数据库”子菜单：列出所有 individual 库，当前活动库打勾"""
        self.switch_menu.delete(0, tk.END)
        active_path = os.path.normpath(database_manager.get_active_db_path())
        for db_path in database_manager.list_databases():
            name = display_db_name(db_path)
            label = f'✓ {name}' if os.path.normpath(db_path) == active_path else f'   {name}'
            self.switch_menu.add_command(
                label=label,
                command=lambda p=db_path: self._switch_database(p))

    def _rebind_services(self):
        """切换数据库后重建所有服务，使其绑定新的活动库"""
        self.auth_service = AuthService()
        self.entity_service = EntityService()
        self.evidence_service = EvidenceService()
        self.report_service = ReportService()
        self.database_service = DatabaseService()

    def _reload_after_db_change(self, message=None):
        """数据库变更后：刷新状态栏、数据库菜单与全部列表数据"""
        self._update_status_bar()
        self._refresh_db_menu()
        self.current_entity_id = None
        self.current_filters = {}
        self._load_entities()
        for lbl in self.entity_labels.values():
            lbl.config(text='')
        if hasattr(self, 'evidence_tree'):
            for item in self.evidence_tree.get_children():
                self.evidence_tree.delete(item)
        if hasattr(self, 'report_text'):
            self.report_text.delete(1.0, tk.END)
        if message:
            messagebox.showinfo('成功', message)

    def _update_status_bar(self):
        """刷新底部状态栏（当前用户 + 当前活动数据库）"""
        db_name = self.database_service.get_database_name()
        self.status_bar.config(
            text=f'当前用户：{self.user.username} | 角色：{USER_ROLES[self.user.role]} | 数据库：{db_name}'
        )

    def _load_entities(self):
        """加载实体列表，应用当前筛选条件"""
        for item in self.entity_tree.get_children():
            self.entity_tree.delete(item)

        # 有筛选条件时使用 filter_entities，否则获取全部
        if self.current_filters:
            entities = self.entity_service.filter_entities(**self.current_filters)
        else:
            entities = self.entity_service.get_all_entities()

        for entity in entities:
            self.entity_tree.insert('', tk.END, iid=entity.id, values=(
                truncate_text(entity.nickname, 20),
                ENTITY_TYPES.get(entity.entity_type, entity.entity_type),
                get_industry_name(entity.scope),
                THREAT_LEVELS.get(entity.threat_level, entity.threat_level)
            ))
        # 列表重建后若无选中实体，右侧详情区回到空面板状态
        if not self.entity_tree.selection():
            self.current_entity_id = None
            self._show_detail_placeholder()

    def _show_filter_dialog(self):
        """打开筛选条件面板"""
        EntityFilterDialog(self.root, self._apply_filters, current_filters=self.current_filters or None)

    def _apply_filters(self, filters):
        """应用筛选条件并刷新列表"""
        self.current_filters = filters
        self._load_entities()
        # 清空详情面板
        for lbl in self.entity_labels.values():
            lbl.config(text='')
        if hasattr(self, 'report_text'):
            self.report_text.delete(1.0, tk.END)

    def _clear_filters(self):
        """清除所有筛选条件"""
        self.current_filters = {}
        self._load_entities()

    def _search_entities(self):
        keyword = self.search_entry.get().strip()
        if not keyword:
            self._load_entities()
            return

        for item in self.entity_tree.get_children():
            self.entity_tree.delete(item)

        entities = self.entity_service.search_entities(keyword)
        for entity in entities:
            self.entity_tree.insert('', tk.END, iid=entity.id, values=(
                truncate_text(entity.nickname, 20),
                ENTITY_TYPES.get(entity.entity_type, entity.entity_type),
                get_industry_name(entity.scope),
                THREAT_LEVELS.get(entity.threat_level, entity.threat_level)
            ))
        if not self.entity_tree.selection():
            self.current_entity_id = None
            self._show_detail_placeholder()

    def _on_entity_select(self, event):
        selection = self.entity_tree.selection()
        if selection:
            self.current_entity_id = selection[0]
            self._show_detail_panels()
            self._load_entity_detail(self.current_entity_id)
            self._load_evidences(self.current_entity_id)
            self._generate_report(self.current_entity_id)
        else:
            # 取消选中：回到未选择实体状态，清空右侧内容并显示空面板
            self.current_entity_id = None
            for lbl in self.entity_labels.values():
                lbl.config(text='')
            if hasattr(self, 'evidence_tree'):
                for item in self.evidence_tree.get_children():
                    self.evidence_tree.delete(item)
            if hasattr(self, 'report_text'):
                self.report_text.delete(1.0, tk.END)
            self._show_detail_placeholder()

    def _load_entity_detail(self, entity_id):
        entity = self.entity_service.get_entity(entity_id)
        if entity:
            self.entity_labels['nickname'].config(text=entity.nickname)
            self.entity_labels['real_name'].config(text=entity.real_name or '未提供')
            self.entity_labels['entity_type'].config(text=ENTITY_TYPES.get(entity.entity_type, entity.entity_type))
            self.entity_labels['scope'].config(text=get_industry_name(entity.scope))
            self.entity_labels['scope_detail'].config(text=entity.scope_detail or '无')
            self.entity_labels['threat_level'].config(text=THREAT_LEVELS.get(entity.threat_level, entity.threat_level))
            self.entity_labels['description'].config(text=entity.description or '无')

    def _load_evidences(self, entity_id):
        for item in self.evidence_tree.get_children():
            self.evidence_tree.delete(item)

        evidences = self.evidence_service.get_evidences_by_entity(entity_id)
        for evidence in evidences:
            self.evidence_tree.insert('', tk.END, iid=evidence.id, values=(
                SEVERITY_LEVELS.get(evidence.severity, evidence.severity),
                truncate_text(evidence.source, 30),
                evidence.collected_at[:19].replace('T', ' ') if evidence.collected_at else ''
            ))

    def _generate_report(self, entity_id):
        report_data, message = self.report_service.generate_entity_report(entity_id)
        if report_data:
            report_text = self.report_service.export_report_to_text(report_data)
            self.report_text.delete(1.0, tk.END)
            self.report_text.insert(tk.END, report_text)

    def _show_create_entity_dialog(self):
        dialog = EntityDialog(self.root, self, mode='create')
        self.root.wait_window(dialog.top)

    def _show_edit_entity_dialog(self):
        if hasattr(self, 'current_entity_id'):
            dialog = EntityDialog(self.root, self, mode='edit', entity_id=self.current_entity_id)
            self.root.wait_window(dialog.top)

    def _delete_entity(self):
        # 删除选中的实体（支持多选）及其所有证据和文件
        selected_ids = self.entity_tree.selection()
        if not selected_ids:
            messagebox.showwarning('提示', '请先选择要删除的实体')
            return

        count = len(selected_ids)
        if messagebox.askyesno(
            '确认删除',
            f'确定要删除选中的 {count} 个实体及其所有证据和文件吗？\n此操作不可撤销！'
        ):
            success, message = self.entity_service.batch_delete_entities(list(selected_ids))
            if success:
                messagebox.showinfo('成功', message)
            else:
                messagebox.showwarning('部分成功', message)

            # 刷新列表并清空详情
            self._load_entities()
            for lbl in self.entity_labels.values():
                lbl.config(text='')
            if hasattr(self, 'report_text'):
                self.report_text.delete(1.0, tk.END)

    def _on_evidence_select(self, event):
        # 查看证据详情，支持打开附件文件和网页来源
        selection = self.evidence_tree.selection()
        if selection:
            evidence = self.evidence_service.get_evidence(selection[0])
            if evidence:
                # 构建详情信息文本
                info = f'严重程度: {SEVERITY_LEVELS.get(evidence.severity, evidence.severity)}\n'
                info += f'来源: {evidence.source or "未填写"}\n'
                info += f'状态: {EVIDENCE_STATUS.get(evidence.status, evidence.status)}\n'
                info += f'收录时间: {evidence.collected_at[:19].replace("T", " ") if evidence.collected_at else "未知"}\n'
                info += f'法律评分: {evidence.legal_score if evidence.legal_score is not None else "null"}\n'
                info += f'道德评分: {evidence.moral_score if evidence.moral_score is not None else "null"}\n'
                if evidence.tags:
                    info += f'标签: {", ".join(evidence.tags)}\n'
                if evidence.file_path:
                    # 显示附件文件名
                    original_name = evidence.file_metadata.get('original_filename', evidence.file_path) if evidence.file_metadata else evidence.file_path
                    info += f'附件: {original_name}\n'
                info += f'\n描述:\n{evidence.description or "未提供"}'

                # 判断来源是否为URL
                is_url = evidence.source and (evidence.source.startswith('http://') or evidence.source.startswith('https://'))

                if evidence.file_path and is_url:
                    # 既有文件又有URL：先问是否打开文件，再问是否打开网页
                    result = messagebox.askyesno('证据详情', info + '\n\n是否查看附件文件？')
                    if result:
                        self._open_evidence_file(evidence)
                    # 再问是否打开网页
                    result2 = messagebox.askyesno('证据详情', '是否在浏览器中打开来源网页？')
                    if result2:
                        import webbrowser
                        webbrowser.open(evidence.source)
                elif evidence.file_path:
                    # 只有文件：询问是否查看文件
                    result = messagebox.askyesno('证据详情', info + '\n\n是否查看附件文件？')
                    if result:
                        self._open_evidence_file(evidence)
                elif is_url:
                    # 只有URL：询问是否打开网页
                    result = messagebox.askyesno('证据详情', info + '\n\n是否在浏览器中打开来源网页？')
                    if result:
                        import webbrowser
                        webbrowser.open(evidence.source)
                else:
                    # 既无文件也无URL：直接显示详情
                    messagebox.showinfo('证据详情', info)

    def _open_evidence_file(self, evidence):
        # 打开证据的附件文件
        from repositories.file_storage_repo import FileStorageRepository
        import os
        file_repo = FileStorageRepository()
        file_path = file_repo.get_file(evidence.entity_id, evidence.file_path)
        if file_path:
            os.startfile(file_path)
        else:
            messagebox.showwarning('提示', '文件不存在')

    def _show_create_evidence_dialog(self):
        if hasattr(self, 'current_entity_id'):
            dialog = EvidenceDialog(self.root, self, mode='create', entity_id=self.current_entity_id)
            self.root.wait_window(dialog.top)

    def _show_edit_evidence_dialog(self):
        selection = self.evidence_tree.selection()
        if selection:
            dialog = EvidenceDialog(self.root, self, mode='edit', evidence_id=selection[0])
            self.root.wait_window(dialog.top)

    def _reject_evidence(self):
        # 管理员审核驳回证据：将证据移至待定区域备份
        selection = self.evidence_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个证据')
            return
        if messagebox.askyesno('确认驳回', '驳回后证据将移至待定区域作为备份，确定要驳回吗？'):
            success, message = self.evidence_service.reject_evidence(selection[0], self.user.username)
            if success:
                messagebox.showinfo('成功', message)
                self._load_evidences(self.current_entity_id)
                self._generate_report(self.current_entity_id)
            else:
                messagebox.showerror('错误', message)

    def _show_staging_area(self):
        # 管理员查看暂存区：移除附件时选择「移入暂存区」的文件及其原证据关联信息
        StagingAreaDialog(self.root)

    def _show_rejected_panel(self):
        # 管理员查看待定区域：被驳回证据（可恢复/永久删除）与重复证据记录（可删除）
        top = tk.Toplevel(self.root)
        top.title('待定区域')
        top.geometry('900x580')
        center_window(top, 900, 580)
        top.transient(self.root)
        top.grab_set()

        notebook = ttk.Notebook(top)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # ===== Tab 1：被驳回证据 =====
        rejected_tab = ttk.Frame(notebook)
        notebook.add(rejected_tab, text='被驳回证据')

        rejected = self.evidence_service.get_all_rejected_evidences()

        frame1 = ttk.Frame(rejected_tab)
        frame1.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        columns1 = ('source', 'description', 'status', 'entity_id', 'rejected_at', 'rejected_by')
        self.rejected_tree = ttk.Treeview(frame1, columns=columns1, show='headings', selectmode='browse')
        for col, text, width in [
            ('source', '来源', 180), ('description', '描述', 250), ('status', '状态', 80),
            ('entity_id', '关联实体ID', 120), ('rejected_at', '驳回时间', 160), ('rejected_by', '驳回人', 100)
        ]:
            self.rejected_tree.heading(col, text=text)
            self.rejected_tree.column(col, width=width, anchor=tk.CENTER)

        scrollbar1 = ttk.Scrollbar(frame1, orient=tk.VERTICAL, command=self.rejected_tree.yview)
        self.rejected_tree.configure(yscrollcommand=scrollbar1.set)
        self.rejected_tree.grid(row=0, column=0, sticky='nsew')
        scrollbar1.grid(row=0, column=1, sticky='ns')
        frame1.grid_rowconfigure(0, weight=1)
        frame1.grid_columnconfigure(0, weight=1)
        lock_treeview_columns(self.rejected_tree)

        for item in rejected:
            desc = item.get('description', '')
            desc_display = desc[:40] + '...' if len(desc) > 40 else desc
            rejected_at = item.get('rejected_at', '')[:19].replace('T', ' ')
            self.rejected_tree.insert('', tk.END, iid=item['id'], values=(
                item.get('source', ''), desc_display, item.get('status', 'pending'),
                item.get('entity_id', ''), rejected_at, item.get('rejected_by', '')
            ))

        btn_frame1 = ttk.Frame(rejected_tab)
        btn_frame1.pack(fill=tk.X, padx=5, pady=5)
        ttk.Button(btn_frame1, text='查看详情', command=self._view_rejected_detail).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame1, text='恢复证据', command=self._restore_rejected).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame1, text='永久删除', command=self._permanent_delete_rejected).pack(side=tk.LEFT, padx=5)

        # ===== Tab 2：重复证据记录 =====
        dup_tab = ttk.Frame(notebook)
        notebook.add(dup_tab, text='重复证据记录')

        duplicates = self.evidence_service.get_all_duplicate_records()

        frame2 = ttk.Frame(dup_tab)
        frame2.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        columns2 = ('entity', 'imported_id', 'existing_id', 'source', 'description', 'file_hash', 'imported_from', 'merged_at')
        self.duplicate_tree = ttk.Treeview(frame2, columns=columns2, show='headings', selectmode='browse')
        for col, text, width in [
            ('entity', '关联实体', 120), ('imported_id', '导入证据ID', 130), ('existing_id', '已有证据ID', 130),
            ('source', '来源', 100), ('description', '描述', 200), ('file_hash', '文件哈希', 110),
            ('imported_from', '导入来源', 100), ('merged_at', '合并时间', 150)
        ]:
            self.duplicate_tree.heading(col, text=text)
            self.duplicate_tree.column(col, width=width, anchor=tk.CENTER)

        scrollbar2 = ttk.Scrollbar(frame2, orient=tk.VERTICAL, command=self.duplicate_tree.yview)
        self.duplicate_tree.configure(yscrollcommand=scrollbar2.set)
        self.duplicate_tree.grid(row=0, column=0, sticky='nsew')
        scrollbar2.grid(row=0, column=1, sticky='ns')
        frame2.grid_rowconfigure(0, weight=1)
        frame2.grid_columnconfigure(0, weight=1)
        lock_treeview_columns(self.duplicate_tree)

        for rec in duplicates:
            entity = self.entity_service.get_entity(rec.get('entity_id')) if rec.get('entity_id') else None
            entity_display = entity.nickname if entity else rec.get('entity_id', '')
            desc = rec.get('description', '')
            desc_display = desc[:30] + '...' if len(desc) > 30 else desc
            fhash = rec.get('file_hash', '')
            fhash_display = fhash[:12] + '...' if len(fhash) > 12 else fhash
            merged_at = rec.get('merged_at', '')[:19].replace('T', ' ')
            self.duplicate_tree.insert('', tk.END, iid=rec['id'], values=(
                entity_display,
                rec.get('imported_evidence_id', ''),
                rec.get('existing_evidence_id', ''),
                rec.get('source', ''),
                desc_display,
                fhash_display,
                rec.get('imported_from', ''),
                merged_at
            ))

        btn_frame2 = ttk.Frame(dup_tab)
        btn_frame2.pack(fill=tk.X, padx=5, pady=5)
        ttk.Button(btn_frame2, text='删除记录', command=self._delete_duplicate_record).pack(side=tk.LEFT, padx=5)
        ttk.Label(btn_frame2, text='记录为并入时发现的重复证据，处理完毕后可删除。',
                  foreground='gray').pack(side=tk.LEFT, padx=10)

        # 底部关闭按钮
        bottom_frame = ttk.Frame(top)
        bottom_frame.pack(fill=tk.X, padx=10, pady=5)
        ttk.Button(bottom_frame, text='关闭', command=top.destroy).pack(side=tk.RIGHT, padx=5)

    def _delete_duplicate_record(self):
        # 删除单条重复证据记录（后期人员处理完毕后清理）
        selection = self.duplicate_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一条记录')
            return
        if messagebox.askyesno('确认删除记录', '删除该重复证据记录后不可恢复，确定删除吗？'):
            self.evidence_service.delete_duplicate_record(selection[0])
            self.duplicate_tree.delete(selection[0])
            messagebox.showinfo('成功', '记录已删除')

    def _view_rejected_detail(self):
        # 查看被驳回证据的详情
        selection = self.rejected_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个证据')
            return

        evidence_id = selection[0]

        # 获取证据信息
        rejected = self.evidence_service.get_all_rejected_evidences()
        evidence = next((e for e in rejected if e['id'] == evidence_id), None)
        if not evidence:
            return

        info = f'证据来源: {evidence["source"] or "未填写"}\n'
        info += f'证据描述: {evidence["description"][:80]}...\n' if evidence["description"] and len(evidence["description"]) > 80 else f'证据描述: {evidence["description"] or "未提供"}\n'
        info += f'法律评分: {evidence["legal_score"] if evidence["legal_score"] is not None else "null"}\n'
        info += f'道德评分: {evidence["moral_score"] if evidence["moral_score"] is not None else "null"}\n'
        info += f'驳回时间: {evidence["rejected_at"][:19].replace("T", " ")}\n'
        info += f'驳回人: {evidence["rejected_by"]}\n'

        messagebox.showinfo('待定证据详情', info)

    def _restore_rejected(self):
        # 从待定区域恢复证据到正式表
        selection = self.rejected_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个证据')
            return
        if messagebox.askyesno('确认恢复', '确定要将该证据恢复到正式列表吗？'):
            self.evidence_service.restore_rejected_evidence(selection[0])
            # 刷新待定列表
            self.rejected_tree.delete(selection[0])
            self._load_evidences(self.current_entity_id)
            self._generate_report(self.current_entity_id)
            messagebox.showinfo('成功', '证据已恢复')

    def _permanent_delete_rejected(self):
        # 从待定区域永久删除证据备份
        selection = self.rejected_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个证据')
            return
        if messagebox.askyesno('确认永久删除', '此操作不可撤销，确定要永久删除该证据吗？'):
            self.evidence_service.delete_rejected_evidence(selection[0])
            self.rejected_tree.delete(selection[0])
            messagebox.showinfo('成功', '证据已永久删除')

    def _show_user_management(self):
        UserManagementDialog(self.root, self.user, self.auth_service)

    def _delete_evidence(self):
        selection = self.evidence_tree.selection()
        if selection:
            if messagebox.askyesno('确认删除', '确定要删除该证据吗？'):
                success, message = self.evidence_service.delete_evidence(selection[0])
                if success:
                    messagebox.showinfo('成功', message)
                    self._load_evidences(self.current_entity_id)
                    self._generate_report(self.current_entity_id)
                else:
                    messagebox.showerror('错误', message)

    def _export_entity_report(self):
        if hasattr(self, 'current_entity_id'):
            import os
            from datetime import datetime
            from tkinter import filedialog

            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            default_filename = f'风险报告_{self.current_entity_id[:8]}_{timestamp}.zip'
            
            zip_path = filedialog.asksaveasfilename(
                defaultextension='.zip',
                filetypes=[('压缩包文件', '*.zip')],
                initialfile=default_filename,
                title='选择导出位置'
            )
            
            if zip_path:
                zip_path, message = self.report_service.export_entity_report_to_zip(self.current_entity_id, zip_path)
                if zip_path:
                    messagebox.showinfo('成功', f'报告已导出到：\n{zip_path}')
                else:
                    messagebox.showerror('错误', message)

    def _export_evidence_report(self):
        selection = self.evidence_tree.selection()
        if selection:
            import os
            from datetime import datetime
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f'evidence_{selection[0][:8]}_{timestamp}.txt'
            output_path = os.path.join(os.path.expanduser('~'), 'Documents', 'reports', filename)

            report_text, message = self.report_service.export_evidence_to_text(selection[0], output_path)
            if report_text:
                messagebox.showinfo('成功', f'报告已导出到：{output_path}')
            else:
                messagebox.showerror('错误', message)

    def _show_user_management(self):
        dialog = UserManagementDialog(self.root, self)
        self.root.wait_window(dialog.top)

    def refresh_entity_list(self):
        self._load_entities()

    def refresh_evidence_list(self):
        if hasattr(self, 'current_entity_id'):
            self._load_evidences(self.current_entity_id)
            self._generate_report(self.current_entity_id)


class EntityDialog:
    def __init__(self, parent, main_window, mode='create', entity_id=None):
        self.parent = parent
        self.main_window = main_window
        self.mode = mode
        self.entity_id = entity_id
        self.entity_service = EntityService()

        self.top = tk.Toplevel(parent)
        self.top.title('新建实体' if mode == 'create' else '编辑实体')
        self.top.geometry('450x400')
        self.top.resizable(False, False)
        center_window(self.top, 450, 400)

        self._create_widgets()

        if mode == 'edit' and entity_id:
            self._load_entity_data()

    def _create_widgets(self):
        form_frame = ttk.Frame(self.top)
        form_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        tk.Label(form_frame, text='昵称：').grid(row=0, column=0, sticky='e', pady=5)
        self.nickname_entry = ttk.Entry(form_frame, width=30)
        self.nickname_entry.grid(row=0, column=1, pady=5)

        tk.Label(form_frame, text='真名：').grid(row=1, column=0, sticky='e', pady=5)
        self.real_name_entry = ttk.Entry(form_frame, width=30)
        self.real_name_entry.grid(row=1, column=1, pady=5)

        tk.Label(form_frame, text='类型：').grid(row=2, column=0, sticky='e', pady=5)
        self.entity_type_var = tk.StringVar()
        self.entity_type_combobox = ttk.Combobox(form_frame, textvariable=self.entity_type_var,
                                                  values=list(ENTITY_TYPES.values()), width=27, state='readonly')
        self.entity_type_combobox.grid(row=2, column=1, pady=5)
        ttk.Button(form_frame, text='?', width=3, command=self._show_type_help).grid(
            row=2, column=2, padx=(5, 0), pady=5)

        tk.Label(form_frame, text='涉及范围：').grid(row=3, column=0, sticky='e', pady=5)
        self.scope_var = tk.StringVar()
        self.scope_combobox = ttk.Combobox(form_frame, textvariable=self.scope_var,
                                           values=list(INDUSTRIES.values()), width=27, state='readonly')
        self.scope_combobox.grid(row=3, column=1, pady=5)

        tk.Label(form_frame, text='领域细分：').grid(row=4, column=0, sticky='e', pady=5)
        self.scope_detail_entry = ttk.Entry(form_frame, width=30)
        self.scope_detail_entry.grid(row=4, column=1, pady=5)

        tk.Label(form_frame, text='描述：').grid(row=5, column=0, sticky='ne', pady=5)
        self.description_text = tk.Text(form_frame, width=30, height=5)
        self.description_text.grid(row=5, column=1, pady=5)

        btn_frame = ttk.Frame(self.top)
        btn_frame.pack(fill=tk.X, padx=20, pady=10)

        ttk.Button(btn_frame, text='确定', command=self._save).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text='取消', command=self.top.destroy).pack(side=tk.RIGHT, padx=5)

    def _load_entity_data(self):
        entity = self.entity_service.get_entity(self.entity_id)
        if entity:
            self.nickname_entry.insert(0, entity.nickname)
            if entity.real_name:
                self.real_name_entry.insert(0, entity.real_name)
            self.entity_type_var.set(ENTITY_TYPES.get(entity.entity_type, entity.entity_type))
            self.scope_var.set(get_industry_name(entity.scope))
            if entity.scope_detail:
                self.scope_detail_entry.insert(0, entity.scope_detail)
            if entity.description:
                self.description_text.insert(tk.END, entity.description)

    def _show_type_help(self):
        """显示实体类型释义：按登记形式判定，帮助用户选择类型"""
        win = tk.Toplevel(self.top)
        win.title('实体类型释义')
        win.geometry('520x340')
        center_window(win, 520, 340)
        win.transient(self.top)
        txt = tk.Text(win, wrap=tk.WORD, padx=10, pady=10)
        txt.insert(tk.END, '类型判定原则：看登记形式，不看性质。\n\n')
        for key in ENTITY_TYPES:
            txt.insert(tk.END, '• ' + ENTITY_TYPE_HELP.get(key, '') + '\n\n')
        txt.config(state=tk.DISABLED)
        txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        ttk.Button(win, text='关闭', command=win.destroy).pack(pady=6)

    def _save(self):
        nickname = self.nickname_entry.get().strip()
        real_name = self.real_name_entry.get().strip() or None
        entity_type_display = self.entity_type_var.get()
        scope_display = self.scope_var.get()
        scope_detail = self.scope_detail_entry.get().strip() or None
        description = self.description_text.get(1.0, tk.END).strip() or None

        if not nickname or not entity_type_display or not scope_display:
            messagebox.showwarning('提示', '请填写必填字段')
            return

        entity_type = next(k for k, v in ENTITY_TYPES.items() if v == entity_type_display)
        scope = next(k for k, v in INDUSTRIES.items() if v == scope_display)

        if self.mode == 'create':
            self.entity_service.create_entity(nickname, entity_type, scope, real_name, description, scope_detail)
            messagebox.showinfo('成功', '实体创建成功')
        else:
            self.entity_service.update_entity(self.entity_id, nickname=nickname, real_name=real_name,
                                              entity_type=entity_type, scope=scope, scope_detail=scope_detail,
                                              description=description)
            messagebox.showinfo('成功', '实体更新成功')

        self.main_window.refresh_entity_list()
        self.top.destroy()


class ScoreSlider(tk.Canvas):
    """基于 Canvas 的评分滑块：轨道、滑块、刻度完全对齐，支持点击轨道/数字/拖动"""

    TRACK_LEFT = 15       # 轨道左端 x
    TRACK_RIGHT = 285     # 轨道右端 x
    TRACK_Y = 10          # 轨道中线 y
    TRACK_HEIGHT = 4      # 轨道高度
    THUMB_WIDTH = 14      # 滑块手柄宽度（减小）
    THUMB_HEIGHT = 7      # 滑块手柄高度（减小，±7）
    TICK_TOP = 3          # 刻度线顶端 y
    TICK_BOTTOM = 17      # 刻度线底端 y
    NUMBER_Y = 28         # 刻度数字 y
    NUMBER_FONT_SIZE = 12 # 数字字体（增大）

    def __init__(self, parent, variable, command=None, state='normal', **kwargs):
        # 安全获取父容器背景色（ttk组件cget可能返回空字符串）
        bg = kwargs.pop('background', None)
        if not bg:
            try:
                bg = parent.cget('background')
            except tk.TclError:
                bg = ''
            if not bg:
                bg = parent.tk.call('ttk::style', 'lookup', parent.winfo_class(), 'background')
            if not bg or bg == '':
                bg = 'SystemButtonFace'  # Windows默认窗口背景
        super().__init__(parent, width=300, height=44, highlightthickness=0, background=bg)
        self._var = variable
        self._command = command
        self._enabled = (state == 'normal')
        self._dragging = False

        # 绘制所有元素
        self._draw()

        # 绑定事件
        self.bind('<Button-1>', self._on_click)
        self.bind('<B1-Motion>', self._on_drag)
        self.bind('<ButtonRelease-1>', self._on_release)
        self.bind('<Configure>', lambda e: self._draw())

    # ---------- 绘制 ----------
    def _draw(self):
        self.delete('all')
        w = self.winfo_width() or 300
        # 自适应宽度
        if w < 280:
            return

        self.TRACK_LEFT = 15
        self.TRACK_RIGHT = w - 15
        track_width = self.TRACK_RIGHT - self.TRACK_LEFT

        # 1. 绘制轨道
        self.create_rectangle(
            self.TRACK_LEFT, self.TRACK_Y - self.TRACK_HEIGHT // 2,
            self.TRACK_RIGHT, self.TRACK_Y + self.TRACK_HEIGHT // 2,
            fill='#CCCCCC', outline='#BBBBBB'
        )

        # 2. 绘制刻度线（每整数1条长刻度，中间0.5刻度短线）
        for i in range(21):  # 0.0 到 10.0，步长0.5
            val = i * 0.5
            x = self._value_to_x(val)
            if i % 2 == 0:
                # 整刻度：长线+数字
                self.create_line(x, self.TICK_TOP, x, self.TICK_BOTTOM, fill='#888888', width=1)
                num = int(val)
                self.create_text(x, self.NUMBER_Y, text=str(num),
                                 fill='#333333', font=('Microsoft YaHei', self.NUMBER_FONT_SIZE))
            else:
                # 半刻度：短线
                self.create_line(x, self.TRACK_Y - 2, x, self.TRACK_Y + 2,
                                 fill='#AAAAAA', width=1)

        # 3. 绘制已选中区域（轨道左侧到滑块位置）
        val = self._var.get()
        thumb_x = self._value_to_x(val)
        self.create_rectangle(
            self.TRACK_LEFT, self.TRACK_Y - self.TRACK_HEIGHT // 2,
            thumb_x, self.TRACK_Y + self.TRACK_HEIGHT // 2,
            fill='#4A90D9', outline='#4A90D9'
        )

        # 4. 绘制滑块手柄
        half = self.THUMB_WIDTH // 2
        self.create_rectangle(
            thumb_x - half, self.TRACK_Y - self.THUMB_HEIGHT,
            thumb_x + half, self.TRACK_Y + self.THUMB_HEIGHT,
            fill='#2C6CB5', outline='#1F4E8C', tags='thumb'
        )

    # ---------- 坐标转换 ----------
    def _value_to_x(self, val):
        """评分值 → Canvas x 坐标"""
        track_width = self.TRACK_RIGHT - self.TRACK_LEFT
        ratio = max(0.0, min(1.0, val / 10.0))
        return self.TRACK_LEFT + ratio * track_width

    def _x_to_value(self, x):
        """Canvas x 坐标 → 评分值（snap 到 0.1）"""
        track_width = self.TRACK_RIGHT - self.TRACK_LEFT
        ratio = max(0.0, min(1.0, (x - self.TRACK_LEFT) / track_width))
        raw = ratio * 10.0
        return round(raw * 10) / 10.0

    def _x_to_int(self, x):
        """Canvas x 坐标 → 最近整数评分"""
        track_width = self.TRACK_RIGHT - self.TRACK_LEFT
        ratio = max(0.0, min(1.0, (x - self.TRACK_LEFT) / track_width))
        return int(round(ratio * 10))

    # ---------- 事件处理 ----------
    def _on_click(self, event):
        if not self._enabled:
            return
        x = event.x
        # 点击数字区域（y 较大）→ 设置整数
        if event.y >= self.NUMBER_Y - 4:
            val = self._x_to_int(x)
            self._set_value(float(val))
            self._dragging = False
            return
        # 点击轨道区域 → 按位置设置，snap 到 0.1
        val = self._x_to_value(x)
        self._dragging = True
        self._set_value(val)

    def _on_drag(self, event):
        if not self._enabled or not self._dragging:
            return
        val = self._x_to_value(event.x)
        self._set_value(val)

    def _on_release(self, event):
        self._dragging = False

    def _set_value(self, val):
        """设置滑块值并触发回调"""
        val = round(max(0.0, min(10.0, val)) * 10) / 10.0
        self._var.set(val)
        self._draw()
        if self._command:
            self._command(val)

    def set_value(self, val):
        """外部设置值（不触发回调循环）"""
        val = round(max(0.0, min(10.0, float(val))) * 10) / 10.0
        self._var.set(val)
        self._draw()

    def configure_state(self, state):
        """设置启用/禁用状态"""
        self._enabled = (state == 'normal')
        if self._enabled:
            self.config(cursor='hand2')
        else:
            self.config(cursor='arrow')
        self._draw()


class CopyCutSwitch(tk.Canvas):
    """复制/剪切分段开关：两个并排胶囊，点击切换，选中项蓝底白字突出"""

    WIDTH = 260
    HEIGHT = 32
    GAP = 4          # 两段之间间隙
    SIDE_PAD = 10    # 左右内边距
    RADIUS = 10      # 圆角半径

    ACTIVE_BG = '#0078d7'
    ACTIVE_FG = '#ffffff'
    INACTIVE_BG = '#e1e1e1'
    INACTIVE_FG = '#1f1f1f'

    def __init__(self, parent, variable=None, command=None, **kwargs):
        bg = kwargs.pop('background', None)
        if not bg:
            try:
                bg = parent.cget('background')
            except tk.TclError:
                bg = ''
            if not bg:
                bg = parent.tk.call('ttk::style', 'lookup', parent.winfo_class(), 'background')
            if not bg or bg == '':
                bg = 'SystemButtonFace'
        super().__init__(parent, width=self.WIDTH, height=self.HEIGHT,
                         highlightthickness=0, background=bg)
        self._command = command
        self._copy = True
        self._draw()

        self.bind('<Button-1>', self._on_click)
        self.bind('<Configure>', lambda e: self._draw())

    @staticmethod
    def _rounded_rect(canvas, x1, y1, x2, y2, r, **kwargs):
        """在 canvas 上绘制圆角矩形（smooth 多边形）"""
        points = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return canvas.create_polygon(points, smooth=True, **kwargs)

    def _draw(self):
        self.delete('all')
        w = self.winfo_width() or self.WIDTH
        h = self.winfo_height() or self.HEIGHT
        if w < 200:
            return
        seg_w = (w - self.SIDE_PAD * 2 - self.GAP) // 2
        top = 2
        bottom = h - 2
        left1 = self.SIDE_PAD
        left2 = left1 + seg_w + self.GAP

        # 左段：复制文件
        copy_active = self._copy
        self._rounded_rect(self, left1, top, left1 + seg_w, bottom, self.RADIUS,
                           fill=self.ACTIVE_BG if copy_active else self.INACTIVE_BG,
                           outline='')
        self.create_text(left1 + seg_w // 2, h // 2, text='复制文件',
                         fill=self.ACTIVE_FG if copy_active else self.INACTIVE_FG,
                         font=('Microsoft YaHei', 10))

        # 右段：剪切文件
        self._rounded_rect(self, left2, top, left2 + seg_w, bottom, self.RADIUS,
                           fill=self.ACTIVE_BG if not copy_active else self.INACTIVE_BG,
                           outline='')
        self.create_text(left2 + seg_w // 2, h // 2, text='剪切文件',
                         fill=self.ACTIVE_FG if not copy_active else self.INACTIVE_FG,
                         font=('Microsoft YaHei', 10))

    def _on_click(self, event):
        w = self.winfo_width() or self.WIDTH
        seg_w = (w - self.SIDE_PAD * 2 - self.GAP) // 2
        left1 = self.SIDE_PAD
        left2 = left1 + seg_w + self.GAP
        if left1 <= event.x <= left1 + seg_w:
            self._copy = True
        elif left2 <= event.x <= left2 + seg_w:
            self._copy = False
        else:
            return
        self._draw()
        if self._command:
            self._command(self._copy)

    def set_copy(self, copy):
        """外部设置：copy=True 表示复制，False 表示剪切"""
        self._copy = bool(copy)
        self._draw()

    def is_copy(self):
        """返回当前是否为复制模式（True=复制，False=剪切）"""
        return self._copy


class RemoveFileDialog(tk.Toplevel):
    """附件处理方式选择：移除已有附件时，或更换附件时处理原附件时弹出"""

    WIDTH = 520
    HEIGHT = 340

    PURPOSES = {
        'remove': ('移除证据文件', '请选择移除方式（保存时生效）：', None),
        'replace': ('更换证据文件', '请选择原附件的处理方式（保存时生效）：',
                    '确认后继续选择新文件；保存时原附件按所选方式处理。'),
    }

    # 选项按风险从低到高排列，图标颜色即风险提示（绿=可逆 / 黄=需谨慎 / 红=不可逆）
    OPTIONS = (
        (FILE_REMOVE_STAGING, 'safe', '移入暂存区', '移动并记录原证据信息，便于后续恢复'),
        (FILE_REMOVE_SOFT, 'warn', '软删除', '移入回收站，可随时恢复'),
        (FILE_REMOVE_HARD, 'danger', '硬删除', '从磁盘彻底删除文件，不可恢复'),
    )

    ICON_COLORS = {'safe': '#1a7f37', 'warn': '#d99b00', 'danger': '#c02020'}

    def __init__(self, parent, filename, purpose='remove'):
        super().__init__(parent)
        self.result = None
        self.mode_var = tk.StringVar(value=FILE_REMOVE_STAGING)
        self._icons = []   # 保持 PhotoImage 引用，避免被回收后图标消失

        title, question, hint = self.PURPOSES.get(purpose, self.PURPOSES['remove'])
        self.title(title)
        self.geometry(f'{self.WIDTH}x{self.HEIGHT}')
        self.resizable(False, False)
        center_window(self, self.WIDTH, self.HEIGHT)
        self.transient(parent)

        ttk.Label(self, text='该证据已有附件：', font=('', 11, 'bold')).pack(
            anchor='w', padx=20, pady=(14, 2))
        ttk.Label(self, text=truncate_filename(filename, 48)).pack(anchor='w', padx=20)
        ttk.Label(self, text=question).pack(anchor='w', padx=20, pady=(12, 4))

        for value, risk, label, desc in self.OPTIONS:
            icon = self._risk_icon(risk)
            self._icons.append(icon)
            ttk.Radiobutton(self, text=f'{label}：{desc}', value=value,
                            variable=self.mode_var, image=icon,
                            compound='left').pack(anchor='w', padx=28, pady=4)

        if hint:
            ttk.Label(self, text=hint, foreground='gray').pack(
                anchor='w', padx=28, pady=(8, 0))

        btn_frame = ttk.Frame(self)
        btn_frame.pack(side=tk.BOTTOM, pady=14)
        ttk.Button(btn_frame, text='确定', command=self._confirm).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text='取消', command=self.destroy).pack(side=tk.RIGHT, padx=5)

        self.grab_set()

    def _confirm(self):
        self.result = self.mode_var.get()
        self.destroy()

    @classmethod
    def ask(cls, parent, filename, purpose='remove'):
        dialog = cls(parent, filename, purpose)
        parent.wait_window(dialog)
        return dialog.result

    def _risk_icon(self, risk, size=16):
        """按风险等级绘制小图标：safe 绿色圆形对勾，warn/danger 黄色/红色三角警告

        图标直接按像素画在 PhotoImage 上（不用 emoji，避免字体缺失时显示成方块），
        非图形区域保持透明，以便与单选按钮底色融合。
        """
        color = self.ICON_COLORS[risk]
        img = tk.PhotoImage(width=size, height=size)
        center = (size - 1) / 2

        def fill_rect(x1, y1, x2, y2, fill):
            img.put(fill, to=(max(0, x1), max(0, y1), min(size, x2), min(size, y2)))

        if risk == 'safe':
            # 圆形底 + 白色对勾
            radius = size / 2 - 1
            for y in range(size):
                for x in range(size):
                    if (x - center) ** 2 + (y - center) ** 2 <= radius ** 2:
                        img.put(color, (x, y))
            self._draw_check(img, size)
        else:
            # 三角警告 + 白色感叹号
            for y in range(size):
                half = (y + 1) * (size / 2) / size
                left = int(round(center - half))
                right = int(round(center + half))
                fill_rect(left, y, right + 1, y + 1, color)
            fill_rect(size // 2 - 1, 4, size // 2 + 1, 10, '#ffffff')
            fill_rect(size // 2 - 1, 11, size // 2 + 1, 13, '#ffffff')
        return img

    @staticmethod
    def _draw_check(img, size):
        """在圆形图标上画白色对勾（两段 2px 粗线）"""
        for (x0, y0), (x1, y1) in (((4, 8), (7, 11)), ((7, 11), (12, 5))):
            steps = max(abs(x1 - x0), abs(y1 - y0))
            for i in range(steps + 1):
                x = round(x0 + (x1 - x0) * i / steps)
                y = round(y0 + (y1 - y0) * i / steps)
                for dx in (0, 1):
                    for dy in (0, 1):
                        if 0 <= x + dx < size and 0 <= y + dy < size:
                            img.put('#ffffff', (x + dx, y + dy))


class StagingAreaDialog(tk.Toplevel):
    """查看暂存区文件：从证据上移除后暂存的文件及其原证据关联信息"""

    WIDTH = 860
    HEIGHT = 460

    COLUMNS = (
        ('staged_name', '暂存文件', 250),
        ('original_filename', '原文件名', 190),
        ('entity_name', '所属实体', 110),
        ('evidence_source', '证据来源', 120),
        ('staged_at', '暂存时间', 140),
    )

    def __init__(self, parent):
        super().__init__(parent)
        import config.settings as settings
        self.staging_dir = settings.STAGING_DIR
        self.evidence_service = EvidenceService()
        self.records = []

        self.title('暂存区文件')
        self.geometry(f'{self.WIDTH}x{self.HEIGHT}')
        self.resizable(False, False)
        center_window(self, self.WIDTH, self.HEIGHT)
        self.transient(parent)
        self.grab_set()

        ttk.Label(self, text='暂存区文件', font=('', 11, 'bold')).pack(
            anchor='w', padx=15, pady=(12, 2))
        ttk.Label(self, text=f'暂存目录：{self.staging_dir}（文件与关联信息均保存在此）',
                  foreground='gray').pack(anchor='w', padx=15)

        table_frame = ttk.Frame(self)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=8)
        self.tree = ttk.Treeview(table_frame, columns=[c[0] for c in self.COLUMNS],
                                 show='headings')
        for key, title, width in self.COLUMNS:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor='w')
        lock_treeview_columns(self.tree)
        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.bind('<Double-1>', lambda e: self._open_file())

        self.empty_label = ttk.Label(self, text='暂存区暂无文件', foreground='gray')

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=15, pady=(0, 12))
        ttk.Button(btn_frame, text='打开文件', command=self._open_file).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='刷新', command=self._load).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='关闭', command=self.destroy).pack(side=tk.RIGHT, padx=5)

        self._load()

    def _load(self):
        self.records = self.evidence_service.get_staging_files()
        for item in self.tree.get_children():
            self.tree.delete(item)
        for index, record in enumerate(self.records):
            self.tree.insert('', tk.END, iid=str(index), values=(
                record.get('staged_name', ''),
                record.get('original_filename', ''),
                record.get('entity_name') or '—',
                record.get('evidence_source') or '—',
                record.get('staged_at') or '—',
            ))
        if self.records:
            self.empty_label.pack_forget()
        else:
            self.empty_label.pack(pady=4)

    def _open_file(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个暂存文件', parent=self)
            return
        record = self.records[int(selection[0])]
        path = os.path.join(self.staging_dir, record.get('staged_name', ''))
        if not os.path.exists(path):
            messagebox.showwarning('提示', '文件不存在，可能已被手工移走', parent=self)
            self._load()
            return
        os.startfile(path)


class EvidenceDialog:
    DIALOG_WIDTH = 500
    DIALOG_HEIGHT = 580

    def __init__(self, parent, main_window, mode='create', entity_id=None, evidence_id=None):
        self.parent = parent
        self.main_window = main_window
        self.mode = mode
        self.entity_id = entity_id
        self.evidence_id = evidence_id
        self.evidence_service = EvidenceService()
        self.is_admin = getattr(main_window, 'user', None) and main_window.user.role == 'admin'
        self._existing_evidence = None   # 编辑模式：该证据原有的附件
        self._file_removed = False       # 是否已请求移除附件（保存时生效）
        # 原附件处理方式（移除附件、或更换附件时处理原附件都用它），默认移入暂存区
        self._detach_mode = FILE_REMOVE_STAGING

        self.top = tk.Toplevel(parent)
        self.top.title('添加证据' if mode == 'create' else '编辑证据')
        self.top.geometry(f'{self.DIALOG_WIDTH}x{self.DIALOG_HEIGHT}')
        self.top.resizable(False, False)
        # 作为主窗口的瞬态子窗口：层级在主界面之上，避免被主窗口盖住
        self.top.transient(parent)
        center_window(self.top, self.DIALOG_WIDTH, self.DIALOG_HEIGHT)
        # 先隐藏，待尺寸与布局确定后统一显示，避免开窗时尺寸变化造成闪动
        self.top.withdraw()

        self._create_widgets()

        if mode == 'edit' and evidence_id:
            self._load_evidence_data()

        self.top.deiconify()

    def _create_widgets(self):
        form_frame = ttk.Frame(self.top)
        form_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        tk.Label(form_frame, text='严重程度：', width=15, anchor='w').grid(row=0, column=0, sticky='w', pady=5)
        self.severity_var = tk.StringVar(value=SEVERITY_AUTO_LABEL)
        self.severity_combobox = ttk.Combobox(form_frame, textvariable=self.severity_var,
                                               values=[SEVERITY_AUTO_LABEL] + list(SEVERITY_LEVELS.values()),
                                               width=25, state='readonly')
        self.severity_combobox.grid(row=0, column=1, sticky='w', pady=5)

        # 法律评分：Canvas 自绘滑块（点击轨道/数字/拖动，0.1步进）
        tk.Label(form_frame, text='法律评分(1-10)：', width=15, anchor='w').grid(row=1, column=0, sticky='w', pady=5)
        self.legal_score_var = tk.DoubleVar(value=0)
        self.legal_score_value = tk.StringVar(value='0')
        self.legal_slider = ScoreSlider(form_frame, variable=self.legal_score_var,
                                         command=lambda v: self._on_score_change(self.legal_score_value, v),
                                         state='normal' if self.is_admin else 'disabled')
        self.legal_slider.grid(row=1, column=1, sticky='w', pady=5)
        ttk.Label(form_frame, textvariable=self.legal_score_value, width=6).grid(row=1, column=2, sticky='w', pady=5)

        # 道德评分：Canvas 自绘滑块（点击轨道/数字/拖动，0.1步进）
        tk.Label(form_frame, text='道德评分(1-10)：', width=15, anchor='w').grid(row=3, column=0, sticky='w', pady=5)
        self.moral_score_var = tk.DoubleVar(value=0)
        self.moral_score_value = tk.StringVar(value='0')
        self.moral_slider = ScoreSlider(form_frame, variable=self.moral_score_var,
                                         command=lambda v: self._on_score_change(self.moral_score_value, v),
                                         state='normal' if self.is_admin else 'disabled')
        self.moral_slider.grid(row=3, column=1, sticky='w', pady=5)
        ttk.Label(form_frame, textvariable=self.moral_score_value, width=6).grid(row=3, column=2, sticky='w', pady=5)

        tk.Label(form_frame, text='来源：', width=15, anchor='w').grid(row=5, column=0, sticky='w', pady=5)
        self.source_entry = ttk.Entry(form_frame, width=30)
        self.source_entry.grid(row=5, column=1, sticky='w', pady=5)

        tk.Label(form_frame, text='标签：', width=15, anchor='w').grid(row=6, column=0, sticky='w', pady=5)
        self.tags_entry = ttk.Entry(form_frame, width=30)
        self.tags_entry.grid(row=6, column=1, sticky='w', pady=5)
        ttk.Label(form_frame, text='(多个标签用逗号分隔)').grid(row=7, column=1, sticky='w', pady=2)

        tk.Label(form_frame, text='描述：', width=15, anchor='w').grid(row=8, column=0, sticky='nw', pady=5)
        self.description_text = tk.Text(form_frame, width=30, height=6)
        self.description_text.grid(row=8, column=1, sticky='w', pady=5)

        # 文件上传区域：证据文件 + 选择文件按钮同一行；已有文件另起一行；复制/剪切开关在其后
        tk.Label(form_frame, text='证据文件：', width=15, anchor='w').grid(row=9, column=0, sticky='w', pady=5)
        file_frame = ttk.Frame(form_frame)
        file_frame.grid(row=9, column=1, pady=5, sticky='w')

        self.file_path_var = tk.StringVar()
        ttk.Button(file_frame, text='选择文件', command=self._select_file).pack(side=tk.LEFT, padx=5)
        self.remove_file_button = ttk.Button(file_frame, text='移除文件',
                                             command=self._remove_file, state='disabled')
        self.remove_file_button.pack(side=tk.LEFT, padx=5)

        # 已有文件：显示所选择文件或已有附件文件名；仅在证据文件有内容时才显示该行
        self.existing_label = tk.Label(form_frame, text='已有文件：', width=15, anchor='w')
        self.existing_label.grid(row=10, column=0, sticky='w', pady=5)
        self.existing_row = ttk.Frame(form_frame)
        self.existing_row.grid(row=10, column=1, pady=5, sticky='w')
        self.existing_file_var = tk.StringVar(value='无文件')
        # 固定宽度防止长文件名撑开窗口把「查看文件」按钮挤出；过长部分将由 truncate_filename 省略
        ttk.Label(self.existing_row, textvariable=self.existing_file_var, width=24, anchor='w').pack(side=tk.LEFT)
        self.view_file_button = ttk.Button(self.existing_row, text='查看文件', command=self._view_file)
        self.view_file_button.pack(side=tk.LEFT, padx=5)
        self.view_file_button.pack_forget()  # 无已有附件时隐藏

        # 复制/剪切开关：保存证据文件时对原文件是复制还是剪切（移动）；同样仅在证据文件有内容时显示
        self.processing_label = tk.Label(form_frame, text='文件处理：', width=15, anchor='w')
        self.processing_label.grid(row=11, column=0, sticky='w', pady=5)
        self.switch_row = ttk.Frame(form_frame)
        self.switch_row.grid(row=11, column=1, pady=5, sticky='w')
        self.copy_cut_switch = CopyCutSwitch(self.switch_row)
        self.copy_cut_switch.pack(side=tk.LEFT)

        # 分别量出两行的高度，供按需隐藏时精确收缩窗口
        self.top.update_idletasks()
        full_height = self.top.winfo_reqheight()
        for widget in self._existing_row_widgets():
            widget.grid_remove()
        self.top.update_idletasks()
        self._existing_row_height = full_height - self.top.winfo_reqheight()
        for widget in self._existing_row_widgets():
            widget.grid()
        for widget in self._processing_row_widgets():
            widget.grid_remove()
        self.top.update_idletasks()
        self._processing_row_height = full_height - self.top.winfo_reqheight()
        for widget in self._processing_row_widgets():
            widget.grid()
        self._file_rows_state = None
        self._update_file_rows()

        btn_frame = ttk.Frame(self.top)
        btn_frame.pack(fill=tk.X, padx=20, pady=10)

        ttk.Button(btn_frame, text='确定', command=self._save).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text='取消', command=self.top.destroy).pack(side=tk.RIGHT, padx=5)

    def _on_score_change(self, value_label, raw):
        """滑块回调：同步显示当前值"""
        val = round(float(raw), 1)
        value_label.set(self._format_score(val))

    def _format_score(self, val):
        """格式化评分显示：0显示为'0'，正数显示实际值"""
        if val is None:
            return '0'
        val = float(val)
        if val == int(val):
            return str(int(val))
        return '{:.1f}'.format(val)

    def _load_evidence_data(self):
        evidence = self.evidence_service.get_evidence(self.evidence_id)
        if evidence:
            self.severity_var.set(SEVERITY_LEVELS.get(evidence.severity, evidence.severity))

            legal_val = evidence.legal_score if evidence.legal_score is not None else 0
            self.legal_slider.set_value(legal_val)
            self.legal_score_value.set(self._format_score(legal_val))

            moral_val = evidence.moral_score if evidence.moral_score is not None else 0
            self.moral_slider.set_value(moral_val)
            self.moral_score_value.set(self._format_score(moral_val))

            self.source_entry.insert(0, evidence.source)
            if evidence.tags:
                self.tags_entry.insert(0, ', '.join(evidence.tags))
            self.description_text.insert(tk.END, evidence.description or '')

            # 显示已有文件信息
            if evidence.file_path:
                original_name = evidence.file_metadata.get('original_filename', evidence.file_path) if evidence.file_metadata else evidence.file_path
                self.existing_file_var.set(truncate_filename(original_name))
                self._existing_evidence = evidence
                self.view_file_button.pack(side=tk.LEFT, padx=5)
            else:
                self.existing_file_var.set('无文件')
                self.view_file_button.pack_forget()
            self._update_file_rows()
            self._update_remove_button()

    def _file_rows_widgets(self):
        """「已有文件」「文件处理」两行的全部控件（标签 + 内容行）"""
        return self._existing_row_widgets() + self._processing_row_widgets()

    def _existing_row_widgets(self):
        """「已有文件」行的控件"""
        return (self.existing_label, self.existing_row)

    def _processing_row_widgets(self):
        """「文件处理」行的控件（复制/剪切开关）"""
        return (self.processing_label, self.switch_row)

    def _has_attachment(self):
        """当前是否有可移除的文件：本次新选择的文件，或尚未移除的原有附件"""
        if self.file_path_var.get().strip():
            return True
        evidence = self._existing_evidence
        return bool(not self._file_removed and evidence and evidence.file_path)

    def _has_existing_attachment(self):
        """编辑的证据是否还挂着磁盘上确实存在的原附件"""
        evidence = self._existing_evidence
        return bool(self.mode == 'edit' and not self._file_removed
                    and evidence and evidence.file_path)

    def _existing_file_name(self):
        """原附件的原始文件名（用于提示文案）"""
        evidence = self._existing_evidence
        if not evidence or not evidence.file_path:
            return ''
        return (evidence.file_metadata.get('original_filename', evidence.file_path)
                if evidence.file_metadata else evidence.file_path)

    def _update_remove_button(self):
        """「移除文件」仅在确有文件时才可用"""
        self.remove_file_button.config(state='normal' if self._has_attachment() else 'disabled')

    def _clear_file_display(self):
        """回到「无文件」显示：隐藏文件名、查看按钮与两行附属信息"""
        self.existing_file_var.set('无文件')
        self.view_file_button.pack_forget()
        self._update_file_rows()

    def _remove_file(self):
        """移除文件：先撤销本次新选择的文件（回退到原有附件），再点一次则移除原有附件

        新选择的文件只是改指向，随时可撤销；原有附件已在磁盘上，移除需二次确认并选择处理方式。
        """
        if self.file_path_var.get().strip():
            self.file_path_var.set('')
            evidence = self._existing_evidence
            if evidence and evidence.file_path and not self._file_removed:
                original_name = (evidence.file_metadata.get('original_filename', evidence.file_path)
                                 if evidence.file_metadata else evidence.file_path)
                self.existing_file_var.set(truncate_filename(original_name))
                self.view_file_button.pack(side=tk.LEFT, padx=5)
                self._update_file_rows()
            else:
                self._clear_file_display()
        else:
            # 移除磁盘上的原附件：二次确认并选择处理方式
            if self._has_existing_attachment():
                mode = RemoveFileDialog.ask(self.top, self._existing_file_name())
                if not mode:
                    return
                self._detach_mode = mode
            self._file_removed = True
            self._clear_file_display()
        self._update_remove_button()

    def _update_file_rows(self):
        """按当前状态决定附件相关两行的显隐，并相应收缩窗口

        - 「已有文件」：只要还有附件在用（原有附件，或本次新选择的文件）就显示
        - 「文件处理」（复制/剪切）：只有本次确实要上传新文件时才显示，因为它只对新文件生效

        只在状态真变化时调整一次，并保持窗口不可缩放——不切换 resizable（切窗框样式会
        引起整窗重绘闪动），尺寸与居中位置合并为一次 geometry 调用。
        """
        state = (self._has_attachment(), bool(self.file_path_var.get().strip()))
        if state == self._file_rows_state:
            return
        self._file_rows_state = state
        show_existing, show_processing = state
        for widget in self._existing_row_widgets():
            widget.grid() if show_existing else widget.grid_remove()
        for widget in self._processing_row_widgets():
            widget.grid() if show_processing else widget.grid_remove()
        self.top.update_idletasks()
        hidden_height = 0
        if not show_existing:
            hidden_height += self._existing_row_height
        if not show_processing:
            hidden_height += self._processing_row_height
        self.top.geometry(centered_geometry(
            self.top, self.DIALOG_WIDTH, self.DIALOG_HEIGHT - hidden_height))

    def _select_file(self):
        # 编辑已有附件的证据：换文件会让原附件离开证据，先让用户选定处理方式
        if self._has_existing_attachment():
            mode = RemoveFileDialog.ask(
                self.top, self._existing_file_name(), purpose='replace')
            if not mode:
                return
            self._detach_mode = mode
        from tkinter import filedialog
        file_path = filedialog.askopenfilename(
            parent=self.top,
            title='选择证据文件',
            filetypes=[
                ('所有文件', '*.*'),
                ('图片', '*.jpg *.jpeg *.png *.gif *.bmp'),
                ('文档', '*.pdf *.doc *.docx *.txt *.xls *.xlsx'),
                ('视频', '*.mp4 *.avi *.mov *.wmv'),
                ('音频', '*.mp3 *.wav *.flac')
            ]
        )
        if not file_path:
            return
        if self.evidence_service.is_storage_internal(file_path):
            # 存储目录里的文件已经是本程序管理的证据文件，重复导入会造成同一文件被多条证据关联
            messagebox.showwarning(
                '无法导入该文件',
                '所选文件已位于程序的证据存储目录中，不能再次作为证据文件导入。\n\n'
                '如需使用该证据的附件，请在对应证据上直接查看。',
                parent=self.top)
            return
        self.file_path_var.set(file_path)
        self.existing_file_var.set(truncate_filename(file_path))
        self.view_file_button.pack_forget()  # 新选择文件，尚未保存，无附件可查看
        self._file_removed = False           # 重新选择文件即撤销之前的移除请求
        self._update_file_rows()
        self._update_remove_button()
        # 文件对话框关闭后把焦点/层级还给证据面板，避免落到主界面
        self.top.focus_force()
        self.top.lift()

    def _view_file(self):
        evidence = getattr(self, '_existing_evidence', None)
        if not evidence or not evidence.file_path:
            return

        from repositories.file_storage_repo import FileStorageRepository
        file_repo = FileStorageRepository()
        file_path = file_repo.get_file(evidence.entity_id, evidence.file_path)
        if file_path:
            import os
            os.startfile(file_path)
        else:
            messagebox.showwarning('提示', '文件不存在')

    def _save(self):
        severity_display = self.severity_var.get()
        source = self.source_entry.get().strip()
        tags_input = self.tags_entry.get().strip()
        description = self.description_text.get(1.0, tk.END).strip()
        file_path = self.file_path_var.get().strip() or None

        tags = [t.strip() for t in tags_input.split(',')] if tags_input else []

        if not severity_display:
            messagebox.showwarning('提示', '请选择严重程度')
            return

        try:
            # 管理员直接评分：法律/道德评分作为最终评分（无需评审意见）
            legal_score = None
            moral_score = None
            if self.is_admin:
                # 滑块取值（0 表示未评分）
                legal_val = round(self.legal_score_var.get(), 1)
                legal_score = None if legal_val <= 0 else legal_val

                moral_val = round(self.moral_score_var.get(), 1)
                moral_score = None if moral_val <= 0 else moral_val

            # 严重程度：选择「自动」则按法律/道德评分均分推断；否则信任用户选择
            if severity_display == SEVERITY_AUTO_LABEL:
                severity = infer_severity(legal_score, moral_score)
            else:
                severity = next(k for k, v in SEVERITY_LEVELS.items() if v == severity_display)

            if self.mode == 'create':
                self.evidence_service.create_evidence(
                    entity_id=self.entity_id,
                    source=source,
                    description=description,
                    severity=severity,
                    legal_score=legal_score,
                    moral_score=moral_score,
                    tags=tags,
                    file_path=file_path,
                    cut=not self.copy_cut_switch.is_copy()
                )
            else:
                update_data = {
                    'severity': severity,
                    'source': source,
                    'tags': tags,
                    'description': description,
                    'file_path': file_path,
                    'cut': not self.copy_cut_switch.is_copy(),
                    # 附件处理方式：移除附件、或选了新文件（原附件被替换）时才需要传给服务层
                    'detach_mode': (self._detach_mode
                                    if (self._file_removed or file_path) else None),
                }
                # 评分字段始终更新（0表示清除评分，保存为None）
                update_data['legal_score'] = legal_score
                update_data['moral_score'] = moral_score

                self.evidence_service.update_evidence(evidence_id=self.evidence_id, **update_data)
        except Exception as e:
            # 保存失败（如文件被占用/超限等）：给出明确提示并保持窗口打开，避免界面看似无响应
            import traceback as _tb
            logger.error('保存证据失败：%s\n%s', e, _tb.format_exc())
            messagebox.showerror('保存失败', f'保存时出错：\n{str(e)}')
            return

        messagebox.showinfo('成功', '证据添加成功' if self.mode == 'create' else '证据更新成功')
        self.main_window.refresh_evidence_list()
        self.top.destroy()


class UserManagementDialog:
    def __init__(self, parent, main_window):
        self.parent = parent
        self.main_window = main_window
        self.auth_service = AuthService()

        self.top = tk.Toplevel(parent)
        self.top.title('用户管理')
        self.top.geometry('500x400')
        center_window(self.top, 500, 400)

        self._create_widgets()

    def _create_widgets(self):
        self.user_tree = ttk.Treeview(self.top, columns=('username', 'role', 'created'), show='headings', selectmode='extended')
        self.user_tree.heading('username', text='用户名')
        self.user_tree.heading('role', text='角色')
        self.user_tree.heading('created', text='创建时间')

        self.user_tree.column('username', width=150, anchor=tk.CENTER)
        self.user_tree.column('role', width=100, anchor=tk.CENTER)
        self.user_tree.column('created', width=150, anchor=tk.CENTER)

        self.user_tree.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        lock_treeview_columns(self.user_tree)

        btn_frame = ttk.Frame(self.top)
        btn_frame.pack(fill=tk.X, padx=10, pady=5)

        ttk.Button(btn_frame, text='删除用户', command=self._delete_user).pack(side=tk.RIGHT, padx=5)

        self._load_users()

    def _load_users(self):
        for item in self.user_tree.get_children():
            self.user_tree.delete(item)

        users = self.auth_service.db_repo.get_all_users()
        for user in users:
            self.user_tree.insert('', tk.END, iid=user.id, values=(
                user.username,
                USER_ROLES.get(user.role, user.role),
                user.created_at[:19].replace('T', ' ')
            ))

    def _delete_user(self):
        # 支持多选删除，选中的用户全部删除
        selections = self.user_tree.selection()
        if not selections:
            messagebox.showwarning('提示', '请至少选择一个用户')
            return

        # 过滤掉admin账号
        to_delete = []
        for user_id in selections:
            user = self.auth_service.db_repo.get_user_by_id(user_id)
            if user and user.username == 'admin':
                messagebox.showwarning('提示', '不能删除管理员账号')
            else:
                to_delete.append(user_id)

        if not to_delete:
            return

        usernames = []
        for uid in to_delete:
            u = self.auth_service.db_repo.get_user_by_id(uid)
            usernames.append(u.username if u else uid)

        if messagebox.askyesno('确认删除', f'确定要删除以下 {len(to_delete)} 个用户吗？\n\n{", ".join(usernames)}'):
            for user_id in to_delete:
                self.auth_service.db_repo.delete_user(user_id)
            messagebox.showinfo('成功', f'已成功删除 {len(to_delete)} 个用户')
            self._load_users()


USER_ROLES = {
    'admin': '管理员',
    'viewer': '查看员'
}
