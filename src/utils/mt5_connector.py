import MetaTrader5 as mt5
import logging
import os
import subprocess
import winreg
import json
from typing import List, Optional

logger = logging.getLogger(__name__)

class MT5Connector:
    def __init__(self):
        self.is_initialized = False
        self.auto_detected_path = None

    @staticmethod
    def detect_all_mt5_installations() -> List[str]:
        """检测系统中所有已安装的 MT5"""
        installations = []
        
        # 方法 1: 从注册表读取所有 MT5 安装
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")
            for i in range(winreg.QueryInfoKey(key)[0]):
                subkey_name = winreg.EnumKey(key, i)
                try:
                    subkey = winreg.OpenKey(key, subkey_name)
                    display_name = winreg.QueryValueEx(subkey, "DisplayName")[0]
                    if "MetaTrader 5" in display_name:
                        install_path = winreg.QueryValueEx(subkey, "InstallLocation")[0]
                        terminal_exe = os.path.join(install_path, "terminal64.exe")
                        if os.path.exists(terminal_exe) and terminal_exe not in installations:
                            installations.append(terminal_exe)
                except:
                    continue
        except:
            pass
        
        # 方法 2: 搜索常见安装路径
        common_paths = [
            r"C:\Program Files\MetaTrader 5\terminal64.exe",
            r"C:\Program Files (x86)\MetaTrader 5\terminal64.exe",
        ]
        
        for path in common_paths:
            if os.path.exists(path) and path not in installations:
                installations.append(path)
        
        logger.info(f"✅ 检测到 {len(installations)} 个 MT5 安装")
        return installations

    @staticmethod
    def is_mt5_running() -> bool:
        """检测 MT5 是否正在运行"""
        try:
            import psutil
            # 使用 psutil 更快更可靠
            for proc in psutil.process_iter(['name']):
                try:
                    if proc.info['name'] and 'terminal64.exe' in proc.info['name'].lower():
                        return True
                except (psutil.NoSuchProcess, psutil.AccessDenied, MemoryError):
                    # 进程可能已退出或无权限访问，跳过
                    continue
            return False
        except ImportError:
            # 如果没有 psutil，使用 tasklist
            try:
                result = subprocess.run(
                    ["tasklist", "/FI", "IMAGENAME eq terminal64.exe"],
                    capture_output=True,
                    text=True,
                    timeout=3,  # 添加 3 秒超时
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                )
                return "terminal64.exe" in result.stdout
            except:
                return False

    def initialize(self, path: str = None, login: int = None, password: str = None, server: str = None) -> bool:
        """初始化 MT5 连接（自动检测路径）"""
        #  [关键修复] 始终使用指定的 path，避免多实例冲突
        # 即使 MT5 已在运行，也要指定 path 确保连接到正确的实例
        if not path:
            # 如果没有指定 path，尝试自动检测
            installations = self.detect_all_mt5_installations()
            if not installations:
                logger.error("❌ 未找到 MT5 安装路径，请手动指定或先安装 MT5")
                return False
            # 使用第一个检测到的路径
            path = installations[0]
            self.auto_detected_path = path
            logger.info(f"📁 自动检测到 MT5 路径: {path}")
        
        # 检查 MT5 是否运行
        if self.is_mt5_running():
            logger.info(f"ℹ️ 检测到 MT5 正在运行，将连接到: {path}")
        
        # 初始化 MT5（始终指定 path，确保连接到正确的实例）
        if not mt5.initialize(path=path, timeout=5000):
            logger.error(f" MT5 初始化失败: {mt5.last_error()}")
            return False
        
        self.last_mt5_path = path
        # 如果提供了账号信息则登录，否则使用当前终端已登录的账号（只读观察）
        if login and password and server:
            if not mt5.login(login, password, server):
                logger.error(f"❌ MT5 登录失败: {mt5.last_error()}")
                return False
        
        self.is_initialized = True
        logger.info("✅ MT5 连接成功")
        return True

    def get_available_symbols(self) -> List[str]:
        """获取市场观察列表中所有有行情的品种"""
        if not self.is_initialized:
            return []
        
        # 获取市场观察列表中的品种（比 symbols_get 更精准）
        symbols = mt5.symbols_get()
        if symbols is None:
            return []
        
        # 过滤出有行情的品种（排除禁用的）
        active_symbols = []
        for s in symbols:
            if s.visible:  # visible=True 表示在市场观察列表中
                active_symbols.append(s.name)
        
        return sorted(active_symbols)

    def get_klines(self, symbol: str, timeframe=mt5.TIMEFRAME_M15, count: int = 100):
        """获取 K 线数据"""
        if not self.is_initialized:
            return None
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
        if rates is None:
            logger.warning(f"⚠️ 获取 {symbol} K线失败")
            return None
        return rates

    def shutdown(self):
        """关闭连接"""
        if self.is_initialized:
            mt5.shutdown()
            self.is_initialized = False
