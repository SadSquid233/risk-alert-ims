"""外观主题管理：跟随系统明暗 / 浅色 / 深色

Windows 下通过注册表读取系统明暗模式；ttk 统一使用 clam 基础主题（浅色/深色共用），
仅切换配色。vista 与 clam 两种主题的默认内距/边框宽度/字体度量不同，若分别用于
浅色和深色会导致每次切换时控件请求尺寸变化、UI 排布重排抖动，故统一同一主题。
tk 控件通过 tk_setPalette + 遍历重设配色。
主题偏好持久化到 data/theme_config.json（exe 打包后位于 Internal/data，升级不触碰）。
"""
import json
import os
import sys
import tkinter as tk
from tkinter import ttk

from config import settings

MODE_SYSTEM = 'system'
MODE_LIGHT = 'light'
MODE_DARK = 'dark'

MODE_LABELS = {
    MODE_SYSTEM: '跟随系统',
    MODE_LIGHT: '浅色',
    MODE_DARK: '深色',
}

# 浅色/深色调色板
_PALETTES = {
    MODE_LIGHT: {
        'bg': '#f0f0f0',
        'fg': '#1f1f1f',
        'widget_bg': '#ffffff',
        'select_bg': '#0078d7',
        'select_fg': '#ffffff',
        'tree_heading_bg': '#ececec',
        'tree_heading_fg': '#000000',
        'tree_heading_active': '#dcdcdc',
        'tab_bg': '#ececec',
        'tab_selected': '#ffffff',
        'menu_bg': '#f0f0f0',
        'menu_fg': '#1f1f1f',
        'menu_active_bg': '#0078d7',
        'menu_active_fg': '#ffffff',
        'button_bg': '#e1e1e1',
        'button_active': '#e8e8e8',
        'button_fg': '#1f1f1f',
        'text_bg': '#ffffff',
        'text_fg': '#1f1f1f',
        'disabled_fg': '#a0a0a0',
        'disabled_bg': '#f0f0f0',
        'border': '#d9d9d9',
    },
    MODE_DARK: {
        'bg': '#2b2b2b',
        'fg': '#e6e6e6',
        'widget_bg': '#3c3f41',
        'select_bg': '#0078d7',
        'select_fg': '#ffffff',
        'tree_heading_bg': '#3c3f41',
        'tree_heading_fg': '#ffffff',
        'tree_heading_active': '#4a4d4f',
        'tab_bg': '#3c3f41',
        'tab_selected': '#2b2b2b',
        'menu_bg': '#2b2b2b',
        'menu_fg': '#e6e6e6',
        'menu_active_bg': '#0078d7',
        'menu_active_fg': '#ffffff',
        'button_bg': '#3c3f41',
        'button_active': '#4a4d4f',
        'button_fg': '#e6e6e6',
        'text_bg': '#1e1e1e',
        'text_fg': '#e6e6e6',
        'disabled_fg': '#808080',
        'disabled_bg': '#333333',
        'border': '#555555',
    },
}


def get_system_mode():
    """读取 Windows 系统明暗模式；读取失败时回退浅色"""
    if sys.platform == 'win32':
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize')
            try:
                value, _ = winreg.QueryValueEx(key, 'AppsUseLightTheme')
                return MODE_LIGHT if value else MODE_DARK
            finally:
                winreg.CloseKey(key)
        except OSError:
            pass
    return MODE_LIGHT


def _load_preference():
    """读取主题偏好，默认跟随系统"""
    try:
        with open(settings.THEME_CONFIG_PATH, 'r', encoding='utf-8') as f:
            mode = json.load(f).get('theme')
            if mode in (MODE_SYSTEM, MODE_LIGHT, MODE_DARK):
                return mode
    except (OSError, ValueError):
        pass
    return MODE_SYSTEM


class ThemeManager:
    """全局主题管理器：负责应用配色、持久化偏好、监听系统主题切换"""

    WATCH_INTERVAL_MS = 3000

    def __init__(self):
        self.root = None
        self.mode = MODE_LIGHT
        self._style = None
        self._menus = []
        self._watch_id = None
        self._last_system_mode = None

    @property
    def preference(self):
        return _load_preference()

    def _resolve(self, preference=None):
        preference = preference or self.preference
        if preference == MODE_SYSTEM:
            return get_system_mode()
        return preference

    def apply_theme(self, root, mode=None):
        """对 root 及其全部控件应用主题配色"""
        self.root = root
        self.mode = mode or self._resolve()
        palette = _PALETTES[self.mode]

        self._style = ttk.Style(root)
        # 浅色/深色统一使用 clam 基础主题，仅切换配色；
        # 若浅色用 vista、深色用 clam，两者默认内距/边框宽度/字体度量不同，
        # 每次切换都会引起控件请求尺寸变化，导致 UI 排布重排抖动。
        self._style.theme_use('clam')
        self._configure_ttk(palette)

        root.configure(bg=palette['bg'])
        root.tk_setPalette(
            background=palette['bg'],
            foreground=palette['fg'],
            activeBackground=palette['menu_active_bg'],
            activeForeground=palette['menu_active_fg'],
            selectBackground=palette['select_bg'],
            selectForeground=palette['select_fg'],
            insertBackground=palette['fg'],
            disabledForeground=palette['disabled_fg'],
        )
        # tk_setPalette 会把输入类控件背景也覆盖成窗口色，这里显式指定各控件默认值，
        # 保证登录窗口等后续创建的 tk 控件使用正确的输入框/按钮配色
        root.option_add('*Button.background', palette['button_bg'])
        root.option_add('*Button.foreground', palette['button_fg'])
        root.option_add('*Button.activeBackground', palette['button_active'])
        root.option_add('*Button.activeForeground', palette['button_fg'])
        root.option_add('*Entry.background', palette['widget_bg'])
        root.option_add('*Entry.foreground', palette['fg'])
        root.option_add('*Entry.selectBackground', palette['select_bg'])
        root.option_add('*Entry.selectForeground', palette['select_fg'])
        root.option_add('*Text.background', palette['text_bg'])
        root.option_add('*Text.foreground', palette['text_fg'])
        root.option_add('*Listbox.background', palette['widget_bg'])
        root.option_add('*Listbox.foreground', palette['fg'])
        root.option_add('*Label.background', palette['bg'])
        root.option_add('*Label.foreground', palette['fg'])
        root.option_add('*Frame.background', palette['bg'])
        self._restyle_widgets(root)
        live_menus = []
        for menu in self._menus:
            try:
                if not menu.winfo_exists():
                    continue  # 菜单所属窗口已销毁
            except tk.TclError:
                continue
            self._style_menu(menu, palette)
            live_menus.append(menu)
        self._menus = live_menus

    def set_preference(self, mode):
        """保存主题偏好并立即应用"""
        try:
            os.makedirs(settings.DATA_DIR, exist_ok=True)
            with open(settings.THEME_CONFIG_PATH, 'w', encoding='utf-8') as f:
                json.dump({'theme': mode}, f, ensure_ascii=False, indent=2)
        except OSError:
            pass
        if self.root:
            self.apply_theme(self.root, self._resolve(mode))

    def register_menu(self, menu):
        """登记菜单，主题应用/切换时同步刷新配色"""
        if menu not in self._menus:
            self._menus.append(menu)
            if self.root:
                try:
                    self._style_menu(menu, _PALETTES[self.mode])
                except tk.TclError:
                    pass

    def start_watch(self):
        """启动系统明暗模式监听（跟随系统模式下自动切换配色）"""
        if self._watch_id is None and self.root:
            self._watch()

    def _watch(self):
        if not self.root:
            return
        try:
            system_mode = get_system_mode()
            if system_mode != self._last_system_mode:
                self._last_system_mode = system_mode
                if _load_preference() == MODE_SYSTEM and self.mode != system_mode:
                    self.apply_theme(self.root, system_mode)
        finally:
            try:
                self._watch_id = self.root.after(self.WATCH_INTERVAL_MS, self._watch)
            except tk.TclError:
                self._watch_id = None

    # ---------- ttk 样式 ----------
    def _configure_ttk(self, p):
        style = self._style
        style.configure('.', background=p['bg'], foreground=p['fg'])
        style.configure('TFrame', background=p['bg'])
        style.configure('TLabel', background=p['bg'], foreground=p['fg'])

        style.configure('TButton', background=p['button_bg'], foreground=p['button_fg'],
                        bordercolor=p['border'], focuscolor=p['select_bg'])
        style.map('TButton',
                  background=[('active', p['button_active']), ('pressed', p['button_active'])],
                  foreground=[('disabled', p['disabled_fg'])])

        style.configure('TEntry', fieldbackground=p['widget_bg'], foreground=p['fg'],
                        insertcolor=p['fg'], bordercolor=p['border'])
        style.map('TEntry',
                  fieldbackground=[('disabled', p['disabled_bg'])],
                  foreground=[('disabled', p['disabled_fg'])])

        style.configure('TCombobox', fieldbackground=p['widget_bg'], background=p['widget_bg'],
                        foreground=p['fg'], arrowcolor=p['fg'], bordercolor=p['border'])
        style.map('TCombobox',
                  fieldbackground=[('readonly', p['widget_bg']), ('disabled', p['disabled_bg'])],
                  foreground=[('readonly', p['fg']), ('disabled', p['disabled_fg'])])

        style.configure('TNotebook', background=p['bg'], bordercolor=p['border'])
        # 页签大小按选中态区分：选中页签更大（更突出），未选中页签更小；
        # clam 主题默认会给选中态覆盖较小 padding，这里显式映射覆盖
        tab_padding = [10, 4]
        tab_padding_selected = [16, 8]
        style.configure('TNotebook.Tab', background=p['tab_bg'], foreground=p['fg'],
                        padding=tab_padding)
        style.map('TNotebook.Tab',
                  background=[('selected', p['tab_selected']), ('active', p['tab_bg'])],
                  foreground=[('selected', p['fg'])],
                  padding=[('selected', tab_padding_selected)])

        style.configure('Treeview', background=p['widget_bg'],
                        fieldbackground=p['widget_bg'], foreground=p['fg'],
                        bordercolor=p['border'])
        style.map('Treeview',
                  background=[('selected', p['select_bg'])],
                  foreground=[('selected', p['select_fg'])])
        # 列名加粗并使用更突出的文字颜色，与正文内容区分
        style.configure('Treeview.Heading', background=p['tree_heading_bg'],
                        foreground=p['tree_heading_fg'], relief='flat',
                        font=('', 9, 'bold'))
        style.map('Treeview.Heading',
                  background=[('active', p['tree_heading_active'])])

        style.configure('TScrollbar', background=p['button_bg'], troughcolor=p['widget_bg'],
                        bordercolor=p['border'], arrowcolor=p['fg'])
        style.configure('TPanedwindow', background=p['bg'])
        style.configure('TRadiobutton', background=p['bg'], foreground=p['fg'])
        style.map('TRadiobutton', background=[('active', p['bg'])])
        style.configure('TLabelframe', background=p['bg'], foreground=p['fg'])
        style.configure('TLabelframe.Label', background=p['bg'], foreground=p['fg'])

    # ---------- tk 控件 ----------
    def _restyle_widgets(self, widget):
        p = _PALETTES[self.mode]
        for child in widget.winfo_children():
            if isinstance(child, ttk.Widget):
                # ttk 控件由 ttk 样式系统管理（部分 ttk 控件是 tk 控件子类，
                # 如 ttk.Entry 继承 tk.Entry），不能按 tk 方式设置颜色，跳过。
                pass
            elif isinstance(child, tk.Text):
                child.configure(bg=p['text_bg'], fg=p['text_fg'], insertbackground=p['fg'],
                                selectbackground=p['select_bg'], selectforeground=p['select_fg'])
            elif isinstance(child, tk.Entry):
                child.configure(bg=p['widget_bg'], fg=p['fg'], insertbackground=p['fg'],
                                selectbackground=p['select_bg'], selectforeground=p['select_fg'])
            elif isinstance(child, tk.Listbox):
                child.configure(bg=p['widget_bg'], fg=p['fg'],
                                selectbackground=p['select_bg'], selectforeground=p['select_fg'],
                                highlightbackground=p['border'])
            elif isinstance(child, tk.Button):
                child.configure(bg=p['button_bg'], fg=p['button_fg'],
                                activebackground=p['button_active'], activeforeground=p['button_fg'],
                                disabledforeground=p['disabled_fg'])
            elif isinstance(child, tk.Label):
                child.configure(bg=p['bg'], fg=p['fg'])
            elif isinstance(child, tk.Frame):
                child.configure(bg=p['bg'])
            elif isinstance(child, tk.Canvas):
                child.configure(bg=p['bg'], highlightbackground=p['border'])
            self._restyle_widgets(child)

    def _style_menu(self, menu, p):
        menu.configure(
            bg=p['menu_bg'], fg=p['menu_fg'],
            activebackground=p['menu_active_bg'], activeforeground=p['menu_active_fg'],
            disabledforeground=p['disabled_fg'],
            selectcolor=p['select_bg'],
        )


# 全局单例：各窗口通过它读取/切换主题
theme_manager = ThemeManager()


def _center_offset(win, width, height):
    """窗口居中时左上角相对屏幕的坐标"""
    screen_w = win.winfo_screenwidth()
    screen_h = win.winfo_screenheight()
    x = max(0, (screen_w - width) // 2)
    y = max(0, (screen_h - height) // 2)
    return x, y


def centered_geometry(win, width, height):
    """返回「指定尺寸 + 屏幕居中」的 geometry 字符串。

    尺寸与位置一次设置到位，避免先改尺寸再移动造成的两次重绘（窗口闪动）。
    """
    x, y = _center_offset(win, width, height)
    return f'{width}x{height}+{x}+{y}'


def center_window(win, width=None, height=None):
    """使窗口中心始终位于屏幕正中央。

    可显式传入期望尺寸；未传则取窗口实际尺寸。应在窗口尺寸确定后调用。
    """
    if width is None or height is None:
        win.update_idletasks()
    width = width if width is not None else win.winfo_width()
    height = height if height is not None else win.winfo_height()
    x, y = _center_offset(win, width, height)
    win.geometry(f'+{x}+{y}')
