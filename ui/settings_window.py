"""外观设置窗口：选择主题配色（跟随系统 / 浅色 / 深色）"""
import tkinter as tk
from tkinter import ttk

from ui.theme import (
    MODE_LIGHT,
    MODE_DARK,
    MODE_SYSTEM,
    MODE_LABELS,
    get_system_mode,
    theme_manager,
)


class AppearanceSettingsDialog(tk.Toplevel):
    """外观设置：选择即生效并持久化，无需重启"""

    def __init__(self, parent):
        super().__init__(parent)
        self.title('外观设置')
        self.geometry('400x260')
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.mode_var = tk.StringVar(value=theme_manager.preference)

        ttk.Label(self, text='主题配色', font=('微软雅黑', 11, 'bold')).pack(pady=(14, 6))

        for mode in (MODE_SYSTEM, MODE_LIGHT, MODE_DARK):
            ttk.Radiobutton(
                self,
                text=MODE_LABELS[mode],
                value=mode,
                variable=self.mode_var,
                command=self._on_change,
            ).pack(anchor='w', padx=36, pady=2)

        self.system_hint = ttk.Label(self, text='', foreground='gray')
        self.system_hint.pack(anchor='w', padx=36, pady=4)

        ttk.Label(self, text='选择后立即生效，无需重启程序。', foreground='gray').pack(pady=(2, 6))

        ttk.Button(self, text='关闭', command=self.destroy).pack(pady=8)
        self._update_hint()

    def _on_change(self):
        theme_manager.set_preference(self.mode_var.get())
        self._update_hint()

    def _update_hint(self):
        if self.mode_var.get() == MODE_SYSTEM:
            system_label = MODE_LABELS[get_system_mode()]
            self.system_hint.config(text=f'当前系统为「{system_label}」模式，应用将自动跟随切换。')
        else:
            self.system_hint.config(text='')
