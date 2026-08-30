import tkinter as tk
from tkinter import messagebox
from services.auth_service import AuthService
from config.settings import USER_ROLES
from ui.theme import center_window


class AuthWindow:
    def __init__(self, root, on_login_success):
        self.root = root
        self.on_login_success = on_login_success
        self.auth_service = AuthService()
        
        self.root.title('风险警示信息管理系统 - 登录')
        self.root.geometry('400x350')
        self.root.resizable(False, False)
        # 延迟居中并恢复显示：等控件布局完成后再定位（退出登录切回时 root 仍显示），
        # 使窗口直接以居中位置出现，避免切换时画面闪动
        self.root.update_idletasks()
        self.root.after(0, self._center_and_show)

    def _center_and_show(self):
        center_window(self.root, 400, 350)
        self.root.deiconify()
        self.root.lift()
        
        self._create_widgets()
    
    def _create_widgets(self):
        self.notebook = tk.ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        self.login_frame = tk.Frame(self.notebook)
        self.register_frame = tk.Frame(self.notebook)
        
        self.notebook.add(self.login_frame, text='登录')
        self.notebook.add(self.register_frame, text='注册')
        
        self._create_login_widgets()
        self._create_register_widgets()
    
    def _create_login_widgets(self):
        tk.Label(self.login_frame, text='用户名：', width=10, anchor='w').grid(row=0, column=0, padx=10, pady=10, sticky='w')
        self.login_username_entry = tk.Entry(self.login_frame, width=30)
        self.login_username_entry.grid(row=0, column=1, padx=10, pady=10, sticky='w')
        
        tk.Label(self.login_frame, text='密码：', width=10, anchor='w').grid(row=1, column=0, padx=10, pady=10, sticky='w')
        self.login_password_entry = tk.Entry(self.login_frame, width=30, show='*')
        self.login_password_entry.grid(row=1, column=1, padx=10, pady=10, sticky='w')
        
        self.login_button = tk.Button(self.login_frame, text='登录', command=self.login, width=20)
        self.login_button.grid(row=2, column=0, columnspan=2, pady=20)
        
        self.login_username_entry.insert(0, 'admin')
        self.login_password_entry.insert(0, '123456')
    
    def _create_register_widgets(self):
        tk.Label(self.register_frame, text='用户名：', width=10, anchor='w').grid(row=0, column=0, padx=10, pady=5, sticky='w')
        self.register_username_entry = tk.Entry(self.register_frame, width=30)
        self.register_username_entry.grid(row=0, column=1, padx=10, pady=5, sticky='w')
        
        tk.Label(self.register_frame, text='密码：', width=10, anchor='w').grid(row=1, column=0, padx=10, pady=5, sticky='w')
        self.register_password_entry = tk.Entry(self.register_frame, width=30, show='*')
        self.register_password_entry.grid(row=1, column=1, padx=10, pady=5, sticky='w')
        
        tk.Label(self.register_frame, text='确认密码：', width=10, anchor='w').grid(row=2, column=0, padx=10, pady=5, sticky='w')
        self.register_confirm_entry = tk.Entry(self.register_frame, width=30, show='*')
        self.register_confirm_entry.grid(row=2, column=1, padx=10, pady=5, sticky='w')
        
        tk.Label(self.register_frame, text='角色：', width=10, anchor='w').grid(row=3, column=0, padx=10, pady=5, sticky='w')
        self.register_role_var = tk.StringVar(value='查看员')
        # 注册仅允许创建查看员账号，管理员账号由系统内置或用户管理维护
        self.register_role_combobox = tk.ttk.Combobox(self.register_frame, textvariable=self.register_role_var,
                                                       values=['查看员'], width=27, state='readonly')
        self.register_role_combobox.grid(row=3, column=1, padx=10, pady=5, sticky='w')
        
        self.register_button = tk.Button(self.register_frame, text='注册', command=self.register, width=20)
        self.register_button.grid(row=4, column=0, columnspan=2, pady=20)
    
    def login(self):
        username = self.login_username_entry.get().strip()
        password = self.login_password_entry.get().strip()
        
        if not username or not password:
            messagebox.showwarning('提示', '请输入用户名和密码')
            return
        
        user, message = self.auth_service.login(username, password)
        
        if user:
            messagebox.showinfo('成功', message)
            self.on_login_success(user)
        else:
            messagebox.showerror('错误', message)
    
    def register(self):
        username = self.register_username_entry.get().strip()
        password = self.register_password_entry.get().strip()
        confirm_password = self.register_confirm_entry.get().strip()
        role_display = self.register_role_var.get()
        
        if not username or not password or not confirm_password:
            messagebox.showwarning('提示', '请填写完整信息')
            return
        
        if password != confirm_password:
            messagebox.showwarning('提示', '两次密码输入不一致')
            return
        
        role = next(k for k, v in USER_ROLES.items() if v == role_display)
        
        success, message = self.auth_service.register(username, password, role)
        
        if success:
            messagebox.showinfo('成功', message)
            self.notebook.select(self.login_frame)
            self.register_username_entry.delete(0, tk.END)
            self.register_password_entry.delete(0, tk.END)
            self.register_confirm_entry.delete(0, tk.END)
        else:
            messagebox.showerror('错误', message)
