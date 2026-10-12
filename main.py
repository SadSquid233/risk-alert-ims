import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if getattr(sys, 'frozen', False):
    # 兼容性处理：PyInstaller 运行钩子会在导入 tkinter 前注入 TCL_LIBRARY / TK_LIBRARY，
    # 在当前 Python 3.14 + conda Tcl 8.6.15 组合下，这会导致 Tcl 初始化时报
    # “Can't find a usable init.tcl”。因此先清除这两个变量，待 tkinter 导入后再重新注入。
    os.environ.pop('TCL_LIBRARY', None)
    os.environ.pop('TK_LIBRARY', None)

import ctypes
import tkinter as tk
from tkinter import ttk

if getattr(sys, 'frozen', False):
    meipass = getattr(sys, '_MEIPASS', None) or os.path.dirname(os.path.abspath(sys.executable))
    os.environ['TCL_LIBRARY'] = os.path.join(meipass, '_tcl_data')
    os.environ['TK_LIBRARY'] = os.path.join(meipass, '_tk_data')

from services.database_manager import database_manager
from ui.auth_window import AuthWindow
from ui.main_window import MainWindow
from ui.theme import theme_manager
from config.settings import DATA_DIR, ICON_PATH

# 单实例互斥体句柄：保持全局引用，防止被 GC 回收导致互斥体失效
_SINGLE_INSTANCE_MUTEX = None


def acquire_single_instance():
    """Windows 命名互斥体：确保程序仅允许单实例运行。

    返回 True 表示当前进程获得互斥体（唯一实例，可继续启动）；
    返回 False 表示已有实例在运行，调用方应提示并退出。
    """
    global _SINGLE_INSTANCE_MUTEX
    ERROR_ALREADY_EXISTS = 183
    mutex_name = 'Local\\RiskAlertIMS_SingleInstance'
    handle = ctypes.windll.kernel32.CreateMutexW(None, False, mutex_name)
    if ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        ctypes.windll.kernel32.CloseHandle(handle)
        return False
    _SINGLE_INSTANCE_MUTEX = handle
    return True


def show_already_running():
    """提示程序已在运行（使用 Windows 原生消息框，避免重复创建 Tk 界面）"""
    ctypes.windll.user32.MessageBoxW(
        None,
        '程序已在运行中，请勿重复启动。\n如需切换数据库请在已打开的程序内操作。',
        '风险警示信息管理系统',
        0x40  # MB_OK | MB_ICONINFORMATION
    )


def apply_window_icon(root):
    """设置程序图标。

    用 -default 形式，除了主窗口，之后创建的所有顶层窗口（各对话框 Toplevel）
    都会继承同一图标，无需逐个设置。图标文件缺失时静默跳过，不影响启动。
    """
    if not os.path.exists(ICON_PATH):
        return
    try:
        root.iconbitmap(ICON_PATH)
        root.iconbitmap(default=ICON_PATH)
    except tk.TclError:
        pass


class App:
    def __init__(self):
        # 启动时恢复上次使用的数据库（全局账户库与风险数据库无关）
        database_manager.restore_last_used()

        self.root = tk.Tk()
        apply_window_icon(self.root)
        # 启动即应用外观主题（跟随系统/浅色/深色），并监听系统明暗切换
        theme_manager.apply_theme(self.root)
        theme_manager.start_watch()

        self.current_user = None
        self.main_window = None
        
        self._show_auth_window()
    
    def _show_auth_window(self):
        # 退出登录或首次启动时调用：清理主窗口，显示登录窗口
        if self.main_window:
            self.main_window = None

        # 先隐藏窗口，待新窗口布局+居中完成后统一显示，避免切换时画面闪动
        self.root.withdraw()

        # 清理root上的所有控件
        for widget in self.root.winfo_children():
            widget.destroy()
        
        # 重置窗口标题和大小
        self.root.title('风险警示信息管理系统 - 登录')
        
        AuthWindow(self.root, self._on_login_success)
    
    def _on_login_success(self, user):
        self.current_user = user

        # 先隐藏窗口，待主窗口布局+居中完成后统一显示，避免切换时画面闪动
        self.root.withdraw()
        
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
    # 先初始化运行日志（写入 data/app.log），后续错误与关键事件统一记录
    from utils.logger import get_logger
    log = get_logger()

    # 单实例保护：已有实例在运行则提示并退出，避免多开并发修改同一数据库
    if sys.platform == 'win32' and not acquire_single_instance():
        show_already_running()
        sys.exit(0)
    try:
        log.info('程序启动（frozen=%s）', getattr(sys, 'frozen', False))
        app = App()
        app.run()
    except Exception as e:
        import traceback
        error_msg = f"Error: {str(e)}\n\n{traceback.format_exc()}"
        print(error_msg)
        log.error('程序异常退出：%s', error_msg)
        try:
            with open(os.path.join(DATA_DIR, 'error.log'), 'w', encoding='utf-8') as f:
                f.write(error_msg)
        except OSError:
            pass
        input("Press Enter to exit...")
