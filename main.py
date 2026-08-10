import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import tkinter as tk
from tkinter import ttk
from services.database_manager import database_manager
from ui.auth_window import AuthWindow
from ui.main_window import MainWindow


class App:
    def __init__(self):
        # 启动时恢复上次使用的数据库（全局账户库与风险数据库无关）
        database_manager.restore_last_used()

        self.root = tk.Tk()
        self.current_user = None
        self.main_window = None
        
        self._show_auth_window()
    
    def _show_auth_window(self):
        # 退出登录或首次启动时调用：清理主窗口，显示登录窗口
        if self.main_window:
            self.main_window = None
        
        # 清理root上的所有控件
        for widget in self.root.winfo_children():
            widget.destroy()
        
        # 重置窗口标题和大小
        self.root.title('风险警示信息管理系统 - 登录')
        
        AuthWindow(self.root, self._on_login_success)
    
    def _on_login_success(self, user):
        self.current_user = user
        
        # 清理登录窗口控件
        for widget in self.root.winfo_children():
            widget.destroy()
        
        # 创建主窗口，传入退出登录回调
        self.main_window = MainWindow(self.root, user, on_logout=self._show_auth_window)
        
        self.root.protocol('WM_DELETE_WINDOW', self._on_close)
    
    def _on_close(self):
        self.root.destroy()
    
    def run(self):
        self.root.mainloop()


if __name__ == '__main__':
    try:
        app = App()
        app.run()
    except Exception as e:
        import traceback
        error_msg = f"Error: {str(e)}\n\n{traceback.format_exc()}"
        print(error_msg)
        with open('error.log', 'w', encoding='utf-8') as f:
            f.write(error_msg)
        input("Press Enter to exit...")