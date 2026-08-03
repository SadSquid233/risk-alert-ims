import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from datetime import datetime
from services.entity_service import EntityService
from services.evidence_service import EvidenceService
from services.report_service import ReportService
from services.auth_service import AuthService
from services.review_service import ReviewService
from services.database_service import DatabaseService
from utils.industry_utils import get_industry_name, truncate_text
from config.settings import THREAT_LEVELS, SEVERITY_LEVELS, ENTITY_TYPES, EVIDENCE_STATUS, INDUSTRIES, USER_ROLES


class EntityFilterDialog(tk.Toplevel):
    """对象筛选面板：自由增删筛选条件，按字段过滤对象列表"""

    # 可用筛选字段定义：(字段显示名, 字段key, 输入类型)
    FILTER_FIELDS = {
        '昵称': ('昵称', 'nickname', 'text_mode'),
        '真名': ('真名', 'real_name', 'text_mode'),
        '对象类型': ('对象类型', 'entity_type', 'enum'),
        '涉及范围': ('涉及范围', 'scope', 'enum'),
        '警示级别': ('警示级别', 'threat_level', 'enum'),
    }

    MATCH_MODES = ['完全匹配', '包含匹配', '分词匹配', '正则匹配']

    def __init__(self, parent, on_apply, current_filters=None):
        super().__init__(parent)
        self.title('筛选条件')
        self.geometry('480x400')
        self.resizable(False, False)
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
            '  例：输入"张.\{0,2\}" → 匹配"张三丰"、"张三"，\n'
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
            if display in self.FILTER_FIELDS:
                return
            self._restore_row('对象类型', display)

        # scope
        if filters.get('scope'):
            display = INDUSTRIES.get(filters['scope'], filters['scope'])
            self._restore_row('涉及范围', display)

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


class MainWindow:
    def __init__(self, root, user, on_logout=None):
        self.root = root
        self.user = user
        self.on_logout = on_logout  # 退出登录回调函数
        self.auth_service = AuthService()
        self.entity_service = EntityService()
        self.evidence_service = EvidenceService()
        self.report_service = ReportService()
        self.review_service = ReviewService()
        self.database_service = DatabaseService()
        self.permissions = self.auth_service.get_user_permissions(user.role)
        self.current_filters = {}  # 当前生效的筛选条件

        self.root.title(f'风险警示信息管理系统 - {user.username}')
        self.root.geometry('1200x800')

        self._create_widgets()
        self._load_entities()

    def _create_widgets(self):
        menubar = tk.Menu(self.root)

        # 评审菜单（仅编辑员/管理员等评审相关角色可见）
        review_menu = tk.Menu(menubar, tearoff=0)
        if self.permissions.get('submit_review', False) or self.permissions.get('view_reviews', False):
            review_menu.add_command(label='待评审面板', command=self._show_review_panel)
            menubar.add_cascade(label='评审', menu=review_menu)

        manage_menu = tk.Menu(menubar, tearoff=0)
        if self.permissions['manage_users']:
            manage_menu.add_command(label='用户管理', command=self._show_user_management)
        if self.permissions['approve_evidence']:
            manage_menu.add_separator()
            manage_menu.add_command(label='待定区域', command=self._show_rejected_panel)
        menubar.add_cascade(label='管理', menu=manage_menu)

        # 数据库菜单
        db_menu = tk.Menu(menubar, tearoff=0)
        db_menu.add_command(label='导出数据库', command=self._export_database)
        db_menu.add_command(label='导入数据库', command=self._import_database)
        menubar.add_cascade(label='数据库', menu=db_menu)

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

        db_name = self.database_service.get_database_name()
        self.status_bar = ttk.Label(status_frame, text=f'当前用户：{self.user.username} | 角色：{USER_ROLES[self.user.role]} | 数据库：{db_name}', anchor=tk.W)
        self.status_bar.pack(side=tk.LEFT)

        self.logout_button = ttk.Button(status_frame, text='退出登录', command=self._logout)
        self.logout_button.pack(side=tk.LEFT, padx=10)

        main_content = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_content.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        left_frame = ttk.Frame(main_content, width=300)
        right_frame = ttk.Frame(main_content, width=900)

        main_content.add(left_frame, weight=1)
        main_content.add(right_frame, weight=3)

        self._create_entity_list(left_frame)
        self._create_detail_panel(right_frame)

    def _create_entity_list(self, parent):
        ttk.Label(parent, text='对象列表').pack(pady=5)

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

        # 对象列表底部按钮区：新建 / 编辑 / 删除
        entity_btn_frame = ttk.Frame(parent)
        entity_btn_frame.pack(fill=tk.X, padx=5, pady=5)

        if self.permissions['create_entity']:
            self.add_entity_button = ttk.Button(entity_btn_frame, text='新建对象', command=self._show_create_entity_dialog)
            self.add_entity_button.pack(side=tk.LEFT, padx=5)

        if self.permissions['edit_entity']:
            self.edit_entity_button = ttk.Button(entity_btn_frame, text='编辑对象', command=self._show_edit_entity_dialog)
            self.edit_entity_button.pack(side=tk.LEFT, padx=5)

        if self.permissions['delete_entity']:
            self.delete_entity_button = ttk.Button(entity_btn_frame, text='删除对象', command=self._delete_entity)
            self.delete_entity_button.pack(side=tk.RIGHT, padx=5)

        self.filter_button = ttk.Button(entity_btn_frame, text='筛选对象', command=self._show_filter_dialog)
        self.filter_button.pack(side=tk.RIGHT, padx=5)

    def _create_detail_panel(self, parent):
        notebook = ttk.Notebook(parent)
        notebook.pack(fill=tk.BOTH, expand=True)

        self.entity_detail_frame = ttk.Frame(notebook)
        self.evidence_list_frame = ttk.Frame(notebook)
        self.report_frame = ttk.Frame(notebook)

        notebook.add(self.entity_detail_frame, text='对象详情')
        notebook.add(self.evidence_list_frame, text='证据列表')
        notebook.add(self.report_frame, text='分析报告')

        self._create_entity_detail_widgets()
        self._create_evidence_list_widgets()
        self._create_report_widgets()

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

        self.evidence_tree = ttk.Treeview(self.evidence_list_frame, columns=('severity', 'source', 'status', 'collected'), show='headings')
        self.evidence_tree.heading('severity', text='严重程度')
        self.evidence_tree.heading('source', text='来源')
        self.evidence_tree.heading('status', text='状态')
        self.evidence_tree.heading('collected', text='收录时间')

        self.evidence_tree.column('severity', width=80, anchor=tk.CENTER)
        self.evidence_tree.column('source', width=200, anchor=tk.CENTER)
        self.evidence_tree.column('status', width=80, anchor=tk.CENTER)
        self.evidence_tree.column('collected', width=120, anchor=tk.CENTER)

        self.evidence_tree.pack(fill=tk.BOTH, expand=True, padx=10)

        # 单击只选中行，双击才打开证据详情查看
        self.evidence_tree.bind('<Double-1>', self._on_evidence_select)

        btn_frame = ttk.Frame(self.evidence_list_frame)
        btn_frame.pack(fill=tk.X, padx=10, pady=5)

        if self.permissions['edit_evidence']:
            ttk.Button(btn_frame, text='编辑证据', command=self._show_edit_evidence_dialog).pack(side=tk.LEFT, padx=5)

        # 评审入口统一收拢到"评审"菜单的"待评审面板"中

        if self.permissions['approve_evidence']:
            ttk.Button(btn_frame, text='审核通过', command=self._approve_evidence).pack(side=tk.LEFT, padx=5)
            ttk.Button(btn_frame, text='审核驳回', command=self._reject_evidence).pack(side=tk.LEFT, padx=5)

        if self.permissions['delete_evidence']:
            ttk.Button(btn_frame, text='删除证据', command=self._delete_evidence).pack(side=tk.LEFT, padx=5)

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

    def _export_database(self):
        """导出当前数据库及证据文件为 zip 压缩包"""
        # 输入自定义名称
        default_name = f'risk_alert_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}'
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
        """从 zip 压缩包导入数据库及证据文件"""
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

        confirm_msg = (
            f'即将导入以下数据库：\n\n'
            f'  数据库文件：{preview["db_filename"]}\n'
            f'  实体数量：{preview["entity_count"]} 个\n'
            f'  证据数量：{preview["evidence_count"]} 条\n'
            f'  证据文件：{preview["file_count"]} 份\n\n'
            f'⚠ 导入后将替换当前所有数据，此操作不可撤销！\n\n'
            f'确定要继续吗？'
        )
        if not messagebox.askyesno('导入预览', confirm_msg):
            return

        if not messagebox.askyesno('再次确认', '真的要替换当前数据库和所有证据文件吗？此操作不可恢复！'):
            return

        try:
            self.database_service.import_database(file_path)
            # 重新初始化所有服务，刷新数据
            self.auth_service = AuthService()
            self.entity_service = EntityService()
            self.evidence_service = EvidenceService()
            self.report_service = ReportService()
            self.review_service = ReviewService()
            self.database_service = DatabaseService()

            # 更新状态栏
            db_name = self.database_service.get_database_name()
            self.status_bar.config(
                text=f'当前用户：{self.user.username} | 角色：{USER_ROLES[self.user.role]} | 数据库：{db_name}'
            )

            # 刷新界面数据
            self._load_entities()

            messagebox.showinfo('成功', f'数据库导入成功！\n导入来源: {preview["db_filename"]}')
        except Exception as e:
            messagebox.showerror('导入失败', f'导入时出错:\n{str(e)}')

    def _load_entities(self):
        """加载对象列表，应用当前筛选条件"""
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

    def _on_entity_select(self, event):
        selection = self.entity_tree.selection()
        if selection:
            self.current_entity_id = selection[0]
            self._load_entity_detail(self.current_entity_id)
            self._load_evidences(self.current_entity_id)
            self._generate_report(self.current_entity_id)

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
                EVIDENCE_STATUS.get(evidence.status, evidence.status),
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
        # 删除选中的对象（支持多选）及其所有证据和文件
        selected_ids = self.entity_tree.selection()
        if not selected_ids:
            messagebox.showwarning('提示', '请先选择要删除的对象')
            return

        count = len(selected_ids)
        if messagebox.askyesno(
            '确认删除',
            f'确定要删除选中的 {count} 个对象及其所有证据和文件吗？\n此操作不可撤销！'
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
                info += f'来源: {evidence.source}\n'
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

    def _approve_evidence(self):
        # 管理员审核通过证据，自动计算道德评分
        selection = self.evidence_tree.selection()
        if selection:
            evidence, message = self.evidence_service.approve_evidence(selection[0])
            if evidence:
                messagebox.showinfo('成功', message)
                self._load_evidences(self.current_entity_id)
                self._generate_report(self.current_entity_id)
            else:
                messagebox.showerror('错误', message)

    def _reject_evidence(self):
        # 管理员审核驳回证据：将证据及评审记录移至待定区域备份
        selection = self.evidence_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个证据')
            return
        if messagebox.askyesno('确认驳回', '驳回后证据及其评审记录将移至待定区域作为备份，确定要驳回吗？'):
            success, message = self.evidence_service.reject_evidence(selection[0], self.user.username)
            if success:
                messagebox.showinfo('成功', message)
                self._load_evidences(self.current_entity_id)
                self._generate_report(self.current_entity_id)
            else:
                messagebox.showerror('错误', message)

    def _submit_review(self, evidence_id):
        # 编辑员提交评审：法律评分 + 道德评分 + 评审意见
        evidence = self.evidence_service.get_evidence(evidence_id)
        if not evidence:
            messagebox.showerror('错误', '证据不存在')
            return

        # 检查是否已评审过
        if self.review_service.has_reviewed(evidence_id, self.user.id):
            messagebox.showwarning('提示', '您已经对该证据提交过评审')
            return

        # 创建评审对话框
        ReviewDialog(self.root, evidence, self.user, self.review_service, self._on_review_submitted)

    def _view_reviews(self, evidence_id):
        # 管理员查看某证据的所有评审记录
        evidence = self.evidence_service.get_evidence(evidence_id)
        if not evidence:
            messagebox.showerror('错误', '证据不存在')
            return

        reviews = self.review_service.get_reviews_by_evidence(evidence_id)
        legal_avg, _ = self.review_service.calculate_legal_score(evidence_id)
        moral_avg, count = self.review_service.calculate_moral_score(evidence_id)

        # 构建评审信息展示
        info = f'证据来源: {evidence.source}\n'
        info += f'证据描述: {evidence.description[:50]}...\n' if evidence.description and len(evidence.description) > 50 else f'证据描述: {evidence.description or "未提供"}\n'
        info += f'评审人数: {count}\n'
        if legal_avg is not None:
            info += f'法律评分均分: {legal_avg}\n'
        if moral_avg is not None:
            info += f'道德评分均分: {moral_avg}\n'
        info += '\n'

        if reviews:
            info += '─' * 50 + '\n'
            for i, review in enumerate(reviews, 1):
                info += f'评审人 #{i}: {review.reviewer_name}\n'
                info += f'  法律评分: {review.legal_score or "未评分"}\n'
                info += f'  道德评分: {review.moral_score}\n'
                info += f'  评审意见: {review.comment or "无"}\n'
                info += f'  评审时间: {review.created_at[:19].replace("T", " ")}\n'
                info += '─' * 50 + '\n'
        else:
            info += '暂无评审记录'

        messagebox.showinfo('评审详情', info)

    def _on_review_submitted(self):
        # 评审提交成功后的回调
        self._load_evidences(self.current_entity_id)
        self._generate_report(self.current_entity_id)
        self._refresh_review_panel()

    def _show_review_panel(self):
        # 待评审面板：显示所有待评审（待审核）的证据，供编辑员提交评审、管理员查看评审
        top = tk.Toplevel(self.root)
        top.title('待评审面板')
        top.geometry('900x550')
        top.transient(self.root)
        top.grab_set()

        frame = ttk.Frame(top)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        columns = ('source', 'description', 'severity', 'review_count', 'entity_id', 'collected_at')
        self.review_tree = ttk.Treeview(frame, columns=columns, show='headings', selectmode='browse')
        self.review_tree.heading('source', text='来源')
        self.review_tree.heading('description', text='描述')
        self.review_tree.heading('severity', text='严重程度')
        self.review_tree.heading('review_count', text='评审人数')
        self.review_tree.heading('entity_id', text='关联对象ID')
        self.review_tree.heading('collected_at', text='收录时间')

        self.review_tree.column('source', width=200, anchor=tk.CENTER)
        self.review_tree.column('description', width=300, anchor=tk.CENTER)
        self.review_tree.column('severity', width=90, anchor=tk.CENTER)
        self.review_tree.column('review_count', width=80, anchor=tk.CENTER)
        self.review_tree.column('entity_id', width=100, anchor=tk.CENTER)
        self.review_tree.column('collected_at', width=150, anchor=tk.CENTER)

        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.review_tree.yview)
        self.review_tree.configure(yscrollcommand=scrollbar.set)
        self.review_tree.grid(row=0, column=0, sticky='nsew')
        scrollbar.grid(row=0, column=1, sticky='ns')

        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        # 操作按钮
        btn_frame = ttk.Frame(top)
        btn_frame.pack(fill=tk.X, padx=10, pady=5)

        if self.permissions.get('submit_review', False):
            ttk.Button(btn_frame, text='提交评审', command=self._review_panel_submit).pack(side=tk.LEFT, padx=5)
        if self.permissions.get('view_reviews', False):
            ttk.Button(btn_frame, text='查看评审', command=self._review_panel_view).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='刷新', command=self._refresh_review_panel).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='关闭', command=top.destroy).pack(side=tk.RIGHT, padx=5)

        self.review_panel_top = top
        self._refresh_review_panel()

    def _refresh_review_panel(self):
        # 刷新待评审面板列表
        if not hasattr(self, 'review_tree') or not self.review_tree.winfo_exists():
            return
        self.review_tree.delete(*self.review_tree.get_children())
        evidences = self.evidence_service.get_pending_evidences()
        for ev in evidences:
            review_count = len(self.review_service.get_reviews_by_evidence(ev.id))
            desc = ev.description or ''
            desc = desc[:80] + '...' if len(desc) > 80 else desc
            self.review_tree.insert('', tk.END, iid=str(ev.id), values=(
                ev.source,
                desc,
                SEVERITY_LEVELS.get(ev.severity, ev.severity),
                review_count,
                ev.entity_id,
                (ev.collected_at or '')[:19].replace('T', ' ')
            ))

    def _review_panel_submit(self):
        # 待评审面板：对选中的证据提交评审
        selection = self.review_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个证据')
            return
        self._submit_review(selection[0])

    def _review_panel_view(self):
        # 待评审面板：查看选中证据的所有评审记录
        selection = self.review_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个证据')
            return
        self._view_reviews(selection[0])

    def _show_rejected_panel(self):
        # 管理员查看待定区域：展示被驳回的证据，支持恢复和永久删除
        rejected = self.evidence_service.get_all_rejected_evidences()

        top = tk.Toplevel(self.root)
        top.title('待定区域 - 驳回证据备份')
        top.geometry('850x550')
        top.transient(self.root)
        top.grab_set()

        # 待定列表
        frame = ttk.Frame(top)
        frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        columns = ('source', 'description', 'status', 'entity_id', 'rejected_at', 'rejected_by')
        self.rejected_tree = ttk.Treeview(frame, columns=columns, show='headings', selectmode='browse')

        self.rejected_tree.heading('source', text='来源')
        self.rejected_tree.heading('description', text='描述')
        self.rejected_tree.heading('status', text='状态')
        self.rejected_tree.heading('entity_id', text='关联对象ID')
        self.rejected_tree.heading('rejected_at', text='驳回时间')
        self.rejected_tree.heading('rejected_by', text='驳回人')

        self.rejected_tree.column('source', width=180, anchor=tk.CENTER)
        self.rejected_tree.column('description', width=250, anchor=tk.CENTER)
        self.rejected_tree.column('status', width=80, anchor=tk.CENTER)
        self.rejected_tree.column('entity_id', width=120, anchor=tk.CENTER)
        self.rejected_tree.column('rejected_at', width=160, anchor=tk.CENTER)
        self.rejected_tree.column('rejected_by', width=100, anchor=tk.CENTER)

        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.rejected_tree.yview)
        self.rejected_tree.configure(yscrollcommand=scrollbar.set)
        self.rejected_tree.grid(row=0, column=0, sticky='nsew')
        scrollbar.grid(row=0, column=1, sticky='ns')
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        # 填充数据
        for item in rejected:
            desc = item.get('description', '')
            desc_display = desc[:40] + '...' if len(desc) > 40 else desc
            rejected_at = item.get('rejected_at', '')[:19].replace('T', ' ')
            self.rejected_tree.insert('', tk.END, iid=item['id'], values=(
                item.get('source', ''),
                desc_display,
                item.get('status', 'pending'),
                item.get('entity_id', ''),
                rejected_at,
                item.get('rejected_by', '')
            ))

        # 操作按钮
        btn_frame = ttk.Frame(top)
        btn_frame.pack(fill=tk.X, padx=10, pady=5)

        ttk.Button(btn_frame, text='查看详情', command=self._view_rejected_detail).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='恢复证据', command=self._restore_rejected).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='永久删除', command=self._permanent_delete_rejected).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text='关闭', command=top.destroy).pack(side=tk.RIGHT, padx=5)

    def _view_rejected_detail(self):
        # 查看被驳回证据的详情及评审记录
        selection = self.rejected_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个证据')
            return

        evidence_id = selection[0]
        reviews = self.evidence_service.db_repo.get_rejected_reviews(evidence_id)

        # 获取证据信息
        rejected = self.evidence_service.get_all_rejected_evidences()
        evidence = next((e for e in rejected if e['id'] == evidence_id), None)
        if not evidence:
            return

        info = f'证据来源: {evidence["source"]}\n'
        info += f'证据描述: {evidence["description"][:80]}...\n' if evidence["description"] and len(evidence["description"]) > 80 else f'证据描述: {evidence["description"] or "未提供"}\n'
        info += f'驳回时间: {evidence["rejected_at"][:19].replace("T", " ")}\n'
        info += f'驳回人: {evidence["rejected_by"]}\n'
        info += f'评审记录数: {len(reviews)}\n\n'

        if reviews:
            info += '─' * 50 + '\n'
            for i, r in enumerate(reviews, 1):
                info += f'评审人 #{i}: {r["reviewer_name"]}\n'
                info += f'  道德评分: {r["moral_score"]}\n'
                info += f'  评审意见: {r.get("comment", "无")}\n'
                info += f'  评审时间: {r["created_at"][:19].replace("T", " ")}\n'
                info += '─' * 50 + '\n'
        else:
            info += '暂无评审记录'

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
        # 从待定区域永久删除证据及评审记录
        selection = self.rejected_tree.selection()
        if not selection:
            messagebox.showwarning('提示', '请先选择一个证据')
            return
        if messagebox.askyesno('确认永久删除', '此操作不可撤销，确定要永久删除该证据及其所有评审记录吗？'):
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
            output_path = os.path.join(os.path.expanduser('~'), 'Documents', 'risk_alert_reports', filename)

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
        self.top.title('新建对象' if mode == 'create' else '编辑对象')
        self.top.geometry('450x400')
        self.top.resizable(False, False)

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
            messagebox.showinfo('成功', '对象创建成功')
        else:
            self.entity_service.update_entity(self.entity_id, nickname=nickname, real_name=real_name,
                                              entity_type=entity_type, scope=scope, scope_detail=scope_detail,
                                              description=description)
            messagebox.showinfo('成功', '对象更新成功')

        self.main_window.refresh_entity_list()
        self.top.destroy()


class EvidenceDialog:
    def __init__(self, parent, main_window, mode='create', entity_id=None, evidence_id=None):
        self.parent = parent
        self.main_window = main_window
        self.mode = mode
        self.entity_id = entity_id
        self.evidence_id = evidence_id
        self.evidence_service = EvidenceService()
        self.is_admin = getattr(main_window, 'user', None) and main_window.user.role == 'admin'

        self.top = tk.Toplevel(parent)
        self.top.title('添加证据' if mode == 'create' else '编辑证据')
        self.top.geometry('500x500')
        self.top.resizable(False, False)

        self._create_widgets()

        if mode == 'edit' and evidence_id:
            self._load_evidence_data()

    def _create_widgets(self):
        form_frame = ttk.Frame(self.top)
        form_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        tk.Label(form_frame, text='严重程度：', width=15, anchor='w').grid(row=0, column=0, sticky='w', pady=5)
        self.severity_var = tk.StringVar(value='中等')
        self.severity_combobox = ttk.Combobox(form_frame, textvariable=self.severity_var,
                                               values=list(SEVERITY_LEVELS.values()), width=25, state='readonly')
        self.severity_combobox.grid(row=0, column=1, sticky='w', pady=5)

        tk.Label(form_frame, text='法律评分(1-10)：', width=15, anchor='w').grid(row=1, column=0, sticky='w', pady=5)
        self.legal_score_entry = ttk.Entry(form_frame, width=10, state='disabled')
        self.legal_score_entry.grid(row=1, column=1, sticky='w', pady=5)

        tk.Label(form_frame, text='道德评分(1-10)：', width=15, anchor='w').grid(row=2, column=0, sticky='w', pady=5)
        self.moral_score_entry = ttk.Entry(form_frame, width=10, state='disabled')
        self.moral_score_entry.grid(row=2, column=1, sticky='w', pady=5)

        tk.Label(form_frame, text='来源：', width=15, anchor='w').grid(row=3, column=0, sticky='w', pady=5)
        self.source_entry = ttk.Entry(form_frame, width=30)
        self.source_entry.grid(row=3, column=1, sticky='w', pady=5)

        tk.Label(form_frame, text='标签：', width=15, anchor='w').grid(row=4, column=0, sticky='w', pady=5)
        self.tags_entry = ttk.Entry(form_frame, width=30)
        self.tags_entry.grid(row=4, column=1, sticky='w', pady=5)
        ttk.Label(form_frame, text='(多个标签用逗号分隔)').grid(row=5, column=1, sticky='w', pady=2)

        tk.Label(form_frame, text='描述：', width=15, anchor='w').grid(row=6, column=0, sticky='nw', pady=5)
        self.description_text = tk.Text(form_frame, width=30, height=6)
        self.description_text.grid(row=6, column=1, sticky='w', pady=5)

        # 文件上传区域
        tk.Label(form_frame, text='证据文件：', width=15, anchor='w').grid(row=7, column=0, sticky='w', pady=5)
        file_frame = ttk.Frame(form_frame)
        file_frame.grid(row=7, column=1, pady=5, sticky='w')

        self.file_path_var = tk.StringVar()
        self.file_label = ttk.Label(file_frame, textvariable=self.file_path_var, width=22)
        self.file_label.pack(side=tk.LEFT)

        ttk.Button(file_frame, text='选择文件', command=self._select_file).pack(side=tk.LEFT, padx=5)

        # 编辑模式下显示已有文件信息
        self.existing_file_frame = ttk.Frame(form_frame)
        self.existing_file_frame.grid(row=8, column=1, pady=2, sticky='w')
        self.existing_file_label = ttk.Label(self.existing_file_frame, text='')
        self.existing_file_label.pack(side=tk.LEFT)
        ttk.Button(self.existing_file_frame, text='查看文件', command=self._view_file).pack(side=tk.LEFT, padx=5)
        self.existing_file_frame.grid_remove()

        btn_frame = ttk.Frame(self.top)
        btn_frame.pack(fill=tk.X, padx=20, pady=10)

        ttk.Button(btn_frame, text='确定', command=self._save).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text='取消', command=self.top.destroy).pack(side=tk.RIGHT, padx=5)

    def _load_evidence_data(self):
        evidence = self.evidence_service.get_evidence(self.evidence_id)
        if evidence:
            self.severity_var.set(SEVERITY_LEVELS.get(evidence.severity, evidence.severity))

            self.legal_score_entry.config(state='normal')
            self.legal_score_entry.delete(0, tk.END)
            self.legal_score_entry.insert(0, str(evidence.legal_score) if evidence.legal_score is not None else 'null')
            self.legal_score_entry.config(state='disabled')

            self.moral_score_entry.config(state='normal')
            self.moral_score_entry.delete(0, tk.END)
            self.moral_score_entry.insert(0, str(evidence.moral_score) if evidence.moral_score is not None else 'null')
            self.moral_score_entry.config(state='disabled')

            self.source_entry.insert(0, evidence.source)
            if evidence.tags:
                self.tags_entry.insert(0, ', '.join(evidence.tags))
            self.description_text.insert(tk.END, evidence.description or '')

            # 显示已有文件信息
            if evidence.file_path:
                original_name = evidence.file_metadata.get('original_filename', evidence.file_path) if evidence.file_metadata else evidence.file_path
                file_size = evidence.file_metadata.get('size', 0) if evidence.file_metadata else 0
                size_str = f'{file_size / 1024:.1f} KB' if file_size < 1024 * 1024 else f'{file_size / 1024 / 1024:.1f} MB'
                self.existing_file_label.config(text=f'已有文件: {original_name} ({size_str})')
                self.existing_file_frame.grid()
                self._existing_evidence = evidence

    def _select_file(self):
        from tkinter import filedialog
        file_path = filedialog.askopenfilename(
            title='选择证据文件',
            filetypes=[
                ('所有文件', '*.*'),
                ('图片', '*.jpg *.jpeg *.png *.gif *.bmp'),
                ('文档', '*.pdf *.doc *.docx *.txt *.xls *.xlsx'),
                ('视频', '*.mp4 *.avi *.mov *.wmv'),
                ('音频', '*.mp3 *.wav *.flac')
            ]
        )
        if file_path:
            self.file_path_var.set(file_path)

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

        if not severity_display or not source:
            messagebox.showwarning('提示', '请填写必填字段（严重程度和来源）')
            return

        severity = next(k for k, v in SEVERITY_LEVELS.items() if v == severity_display)

        if self.mode == 'create':
            self.evidence_service.create_evidence(
                entity_id=self.entity_id,
                source=source,
                description=description,
                severity=severity,
                tags=tags,
                file_path=file_path
            )
            messagebox.showinfo('成功', '证据添加成功')
        else:
            self.evidence_service.update_evidence(
                evidence_id=self.evidence_id,
                severity=severity,
                source=source,
                tags=tags,
                description=description,
                file_path=file_path
            )
            messagebox.showinfo('成功', '证据更新成功')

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


class ReviewDialog:
    """评审对话框：编辑员提交道德评分和评审意见"""

    def __init__(self, parent, evidence, user, review_service, on_submit_callback):
        self.parent = parent
        self.evidence = evidence
        self.user = user
        self.review_service = review_service
        self.on_submit_callback = on_submit_callback

        self.top = tk.Toplevel(parent)
        self.top.title('提交评审')
        self.top.geometry('450x350')
        self.top.resizable(False, False)
        self.top.transient(parent)
        self.top.grab_set()

        self._create_widgets()

    def _create_widgets(self):
        # 证据信息展示
        info_frame = ttk.LabelFrame(self.top, text='证据信息')
        info_frame.pack(fill=tk.X, padx=15, pady=10)

        ttk.Label(info_frame, text=f'来源: {self.evidence.source}').pack(anchor=tk.W, padx=10, pady=3)
        desc = self.evidence.description or "未提供"
        desc = desc[:60] + '...' if len(desc) > 60 else desc
        ttk.Label(info_frame, text=f'描述: {desc}').pack(anchor=tk.W, padx=10, pady=3)

        # 评审表单
        form_frame = ttk.LabelFrame(self.top, text='评审表单')
        form_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)

        # 法律评分（1-10分）
        ttk.Label(form_frame, text='法律评分 (1-10):').grid(row=0, column=0, padx=10, pady=10, sticky=tk.W)
        self.legal_score_var = tk.StringVar(value='5')
        legal_score_spinbox = ttk.Spinbox(form_frame, from_=1, to=10, textvariable=self.legal_score_var, width=10)
        legal_score_spinbox.grid(row=0, column=1, padx=10, pady=10, sticky=tk.W)

        # 道德评分（1-10分）
        ttk.Label(form_frame, text='道德评分 (1-10):').grid(row=1, column=0, padx=10, pady=10, sticky=tk.W)
        self.moral_score_var = tk.StringVar(value='5')
        score_spinbox = ttk.Spinbox(form_frame, from_=1, to=10, textvariable=self.moral_score_var, width=10)
        score_spinbox.grid(row=1, column=1, padx=10, pady=10, sticky=tk.W)

        # 评审意见
        ttk.Label(form_frame, text='评审意见:').grid(row=2, column=0, padx=10, pady=5, sticky=tk.NW)
        self.comment_text = tk.Text(form_frame, width=35, height=5)
        self.comment_text.grid(row=2, column=1, padx=10, pady=5)

        # 按钮区域
        btn_frame = ttk.Frame(self.top)
        btn_frame.pack(fill=tk.X, padx=15, pady=10)

        ttk.Button(btn_frame, text='取消', command=self.top.destroy).pack(side=tk.RIGHT, padx=5)
        ttk.Button(btn_frame, text='提交评审', command=self._submit).pack(side=tk.RIGHT, padx=5)

    def _submit(self):
        # 提交评审
        try:
            legal_score = float(self.legal_score_var.get())
        except ValueError:
            messagebox.showwarning('提示', '请输入有效的法律评分')
            return

        if legal_score < 1 or legal_score > 10:
            messagebox.showwarning('提示', '法律评分必须在1-10之间')
            return

        try:
            moral_score = float(self.moral_score_var.get())
        except ValueError:
            messagebox.showwarning('提示', '请输入有效的道德评分')
            return

        if moral_score < 1 or moral_score > 10:
            messagebox.showwarning('提示', '道德评分必须在1-10之间')
            return

        comment = self.comment_text.get('1.0', tk.END).strip()

        review, message = self.review_service.submit_review(
            evidence_id=self.evidence.id,
            reviewer_id=self.user.id,
            reviewer_name=self.user.username,
            legal_score=legal_score,
            moral_score=moral_score,
            comment=comment
        )

        if review:
            messagebox.showinfo('成功', message)
            self.top.destroy()
            if self.on_submit_callback:
                self.on_submit_callback()
        else:
            messagebox.showerror('错误', message)


USER_ROLES = {
    'admin': '管理员',
    'editor': '编辑员',
    'viewer': '查看员'
}
