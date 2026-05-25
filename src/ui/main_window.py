import sys
import os
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QLineEdit, QPushButton, 
                             QTextEdit, QGroupBox, QListWidget, QAbstractItemView, QMessageBox, QComboBox, QPlainTextEdit)
from PyQt5.QtCore import Qt, pyqtSignal, QThread
from PyQt5.QtGui import QColor
from datetime import datetime

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from utils.config_manager import ConfigManager

class SymbolFetchWorker(QThread):
    """后台获取品种列表的工作线程"""
    finished_signal = pyqtSignal(list)  # 返回品种列表
    error_signal = pyqtSignal(str)       # 返回错误信息
    
    def __init__(self, mt5_path: str):
        super().__init__()
        self.mt5_path = mt5_path

    def run(self):
        import sys
        import os
        sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
        
        from utils.mt5_connector import MT5Connector
        
        try:
            connector = MT5Connector()
            if not connector.initialize(path=self.mt5_path):
                self.error_signal.emit("MT5 初始化失败，请检查路径是否正确")
                return
            
            symbols = connector.get_available_symbols()
            connector.shutdown()
            
            if not symbols:
                self.error_signal.emit("未找到任何品种，请确保 MT5 市场观察列表中有品种")
            else:
                self.finished_signal.emit(symbols)
        except Exception as e:
            self.error_signal.emit(f"获取品种列表失败: {str(e)}")

# 🔧 已移除 ServerStatusWorker - 完全依赖 WebSocket 心跳判断 Server 状态
# WebSocket 连接状态已经足够可靠，无需额外的 HTTP 检测

class PushWorker(QThread):
    """后台推送工作线程"""
    log_signal = pyqtSignal(str)
    status_signal = pyqtSignal(dict)  # {connected: bool, reconnect_count: int, message: str}
    
    def __init__(self, config):
        super().__init__()
        self.config = config
        self.pusher = None
        self.reconnect_count = 0

    def run(self):
        import asyncio
        import sys
        import os
        # 确保能找到 src 目录下的模块
        sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
        
        from collector.data_pusher import DataPusher
        
        def log_wrapper(msg):
            self.log_signal.emit(msg)
            # 🔧 检测连接状态关键词并发送详细状态
            if "[OK] 已连接 Server" in msg:
                self.status_signal.emit({
                    'connected': True,
                    'reconnect_count': self.reconnect_count,
                    'message': '已连接'
                })
            elif "[WARN] [4001]" in msg or "重复连接" in msg:
                self.reconnect_count += 1
                self.status_signal.emit({
                    'connected': False,
                    'reconnect_count': self.reconnect_count,
                    'message': f'重连中 ({self.reconnect_count}次)'
                })
            elif "[WARN] WebSocket 连接断开" in msg or "[CONNECT] 正在连接 Server" in msg:
                self.reconnect_count += 1
                self.status_signal.emit({
                    'connected': False,
                    'reconnect_count': self.reconnect_count,
                    'message': f'重连中 ({self.reconnect_count}次)'
                })
            elif "[FAIL] 连接异常" in msg or "[FAIL] 连接被拒绝" in msg:
                self.reconnect_count += 1
                self.status_signal.emit({
                    'connected': False,
                    'reconnect_count': self.reconnect_count,
                    'message': f'连接失败 ({self.reconnect_count}次)'
                })
            elif "[STOP] 采集器已停止" in msg:
                self.status_signal.emit({
                    'connected': False,
                    'reconnect_count': self.reconnect_count,
                    'message': '已停止'
                })

        try:
            self.pusher = DataPusher(self.config, log_callback=log_wrapper)
            asyncio.run(self.pusher.start())
        except Exception as e:
            self.log_signal.emit(f"[ERROR] 后台任务崩溃: {str(e)}")
            self.status_signal.emit({
                'connected': False,
                'reconnect_count': self.reconnect_count,
                'message': f'错误: {str(e)[:50]}'
            })

    def stop(self):
        if self.pusher:
            self.pusher.stop()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AI Monitor - MT5 Observer (公共行情采集)")
        self.setGeometry(100, 100, 900, 700)  # 增加宽度从 600 到 900，让地址栏能完整显示
        
        # 初始化配置管理器
        self.config_manager = ConfigManager()
        
        # 暗色系去荧光风格
        self.setStyleSheet("""
            QMainWindow { background-color: #1e1e1e; color: #e0e0e0; }
            QLabel { color: #b0b0b0; font-size: 12px; }
            QLineEdit, QListWidget, QComboBox { background-color: #2d2d2d; border: 1px solid #444; color: white; padding: 5px; }
            QPushButton { background-color: #3a3a3a; border: 1px solid #555; padding: 8px; color: white; }
            QPushButton:hover { background-color: #4a4a4a; }
            QTextEdit { background-color: #121212; border: 1px solid #333; color: #00ff00; font-family: Consolas; }
        """)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        
        # 状态栏
        status_bar_layout = QHBoxLayout()
        self.server_status_label = QLabel("  Server: 未连接")
        self.server_status_label.setStyleSheet("QLabel { background-color: #444; color: #ff4444; padding: 5px; border-radius: 3px; }")
        
        # 🔧 新增：WebSocket 连接状态标签
        self.ws_status_label = QLabel("  WS: 未启动")
        self.ws_status_label.setStyleSheet("QLabel { background-color: #444; color: #ffaa00; padding: 5px; border-radius: 3px; }")
        
        self.mt5_status_label = QLabel("  MT5: 未检测")
        self.mt5_status_label.setStyleSheet("QLabel { background-color: #444; color: #ff4444; padding: 5px; border-radius: 3px; }")
        
        status_bar_layout.addWidget(self.server_status_label)
        status_bar_layout.addWidget(self.ws_status_label)
        status_bar_layout.addStretch()
        status_bar_layout.addWidget(self.mt5_status_label)
        layout.addLayout(status_bar_layout)

        # 1. 基础配置
        config_group = QGroupBox("连接配置")
        config_layout = QVBoxLayout()
        
        # MT5 路径选择（下拉框）
        mt5_layout = QHBoxLayout()
        mt5_layout.addWidget(QLabel("MT5 实例:"))
        self.mt5_combo = QComboBox()
        self.mt5_combo.setEditable(True)  # 允许手动输入
        self.mt5_combo.setMinimumWidth(300)
        mt5_layout.addWidget(self.mt5_combo)
        
        self.refresh_mt5_btn = QPushButton("[REFRESH] 刷新 MT5")
        self.refresh_mt5_btn.setStyleSheet("QPushButton { background-color: #2d5a3d; border: 1px solid #4a8; }")
        mt5_layout.addWidget(self.refresh_mt5_btn)
        
        config_layout.addLayout(mt5_layout)
        
        # Server WS 地址配置（改用多行文本框支持换行）
        config_layout.addWidget(QLabel("Server WS 地址:"))
        ws_layout = QHBoxLayout()
        
        self.ws_input = QPlainTextEdit()
        self.ws_input.setPlainText(self.config_manager.get("ws_uri", "ws://localhost:8000/ws/v1/agent/default_account?token=token_default_account"))
        self.ws_input.setMaximumHeight(60)  # 设置最大高度，允许 2-3 行显示
        self.ws_input.setPlaceholderText("ws://服务器IP:8000/ws/v1/agent/default_account?token=xxx")
        ws_layout.addWidget(self.ws_input, stretch=1)
        
        # 保存配置按钮
        self.save_config_btn = QPushButton("💾 保存配置")
        self.save_config_btn.setStyleSheet("QPushButton { background-color: #2d5a3d; border: 1px solid #4a8; padding: 5px 15px; }")
        ws_layout.addWidget(self.save_config_btn)
        
        config_layout.addLayout(ws_layout)
        
        # 🚀 流式推送：固定 1 秒间隔（无需用户配置）
        # 循环每 100ms 检测 tick，但每个品种最少间隔 1 秒推送一次
        
        config_group.setLayout(config_layout)
        layout.addWidget(config_group)

        # 2. MCP 拉取模式提示
        mcp_group = QGroupBox("运行模式")
        mcp_layout = QVBoxLayout()
        mcp_label = QLabel("📡 MCP 拉取模式\nQuantDinger 将按需从 MT5 获取品种数据")
        mcp_label.setStyleSheet("QLabel { color: #00ff00; font-size: 12px; padding: 10px; }")
        mcp_layout.addWidget(mcp_label)
        mcp_group.setLayout(mcp_layout)
        layout.addWidget(mcp_group)

        # 3. 控制按钮
        btn_layout = QHBoxLayout()
        self.start_btn = QPushButton("连接服务")
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setEnabled(False)
        btn_layout.addWidget(self.start_btn)
        btn_layout.addWidget(self.stop_btn)
        layout.addLayout(btn_layout)

        # 4. 实时日志
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        layout.addWidget(self.log_box)

        self.start_btn.clicked.connect(self.on_start)
        self.stop_btn.clicked.connect(self.on_stop)
        self.refresh_mt5_btn.clicked.connect(self.on_refresh_mt5)
        self.save_config_btn.clicked.connect(self.on_save_config)  # 保存配置按钮
        self.worker = None
        self.fetch_worker = None
        
        # 启动时自动加载配置
        self.load_saved_config()
        
        # 延迟检测 MT5（使用定时器避免阻塞 UI）
        from PyQt5.QtCore import QTimer
        QTimer.singleShot(100, self.on_refresh_mt5)
        QTimer.singleShot(3000, self.check_auto_start)  # 3 秒后检查是否自动启动

    def append_log(self, msg):
        try:
            timestamp = datetime.now().strftime('%H:%M:%S')
            log_msg = f"[{timestamp}] {msg}"
            # 同时输出到控制台和 UI
            print(log_msg)
            self.log_box.append(log_msg)
            # 限制日志最大行数为 1000 行，防止内存溢出
            doc = self.log_box.document()
            if doc.blockCount() > 1000:
                cursor = self.log_box.textCursor()
                cursor.movePosition(cursor.Start)
                cursor.select(cursor.BlockUnderCursor)
                cursor.removeSelectedText()
                cursor.deleteChar()  # 删除换行符
        except Exception as e:
            print(f"[ERROR] append_log 错误: {e}")
    
    def on_symbol_search_changed(self, search_text: str):
        """品种搜索过滤"""
        search_text = search_text.upper().strip()
        visible_count = 0
        
        for i in range(self.symbol_list.count()):
            item = self.symbol_list.item(i)
            symbol_name = item.text().upper()
            
            # 如果搜索框为空或包含搜索文本，则显示
            if not search_text or search_text in symbol_name:
                item.setHidden(False)
                visible_count += 1
            else:
                item.setHidden(True)
        
        # 更新品种计数
        self.symbol_count_label.setText(f"显示 {visible_count} / {self.symbol_list.count()} 个品种")
    
    def update_symbol_count(self):
        """更新品种总数显示"""
        total = self.symbol_list.count()
        self.symbol_count_label.setText(f"共 {total} 个品种")
    
    def on_symbols_selection_changed(self):
        """品种选择变化时自动保存"""
        selected_symbols = [item.text() for item in self.symbol_list.selectedItems()]
        if selected_symbols:  # 只有在有选中项时才保存
            self.config_manager.set("selected_symbols", selected_symbols)

    def on_refresh_mt5(self):
        """自动检测所有 MT5 安装"""
        try:
            from utils.mt5_connector import MT5Connector
            
            self.refresh_mt5_btn.setEnabled(False)
            self.refresh_mt5_btn.setText("[SCANNING] 检测中...")
            
            # 检测所有 MT5 安装
            installations = MT5Connector.detect_all_mt5_installations()
            
            # 清空下拉框
            self.mt5_combo.clear()
            
            if installations:
                # 添加所有检测到的 MT5
                for path in installations:
                    display_name = os.path.basename(os.path.dirname(path))
                    self.mt5_combo.addItem(f"{display_name} ({path})")
                
                # 如果有保存的路径，选中它
                saved_path = self.config_manager.get("mt5_path", "")
                if saved_path:
                    for i in range(self.mt5_combo.count()):
                        if saved_path in self.mt5_combo.itemText(i):
                            self.mt5_combo.setCurrentIndex(i)
                            break
                
                # 更新 MT5 状态
                is_running = MT5Connector.is_mt5_running()
                if is_running:
                    self.mt5_status_label.setText("●  MT5: 已安装 | 运行中")
                    self.mt5_status_label.setStyleSheet("QLabel { background-color: #1a472a; color: #00ff00; padding: 5px; border-radius: 3px; font-weight: bold; }")
                else:
                    self.mt5_status_label.setText("  MT5: 已安装 | 未运行")
                    self.mt5_status_label.setStyleSheet("QLabel { background-color: #4a3a00; color: #ffaa00; padding: 5px; border-radius: 3px; }")
                
                self.append_log(f"[OK] 检测到 {len(installations)} 个 MT5 安装")
                # QuantDinger 拉取数据时会按需获取品种，不需要自动获取
                self.append_log("[INFO] QuantDinger 拉取模式：按需获取品种数据")
            else:
                self.mt5_status_label.setText("  MT5: 未安装")
                self.mt5_status_label.setStyleSheet("QLabel { background-color: #444; color: #ff4444; padding: 5px; border-radius: 3px; }")
                self.append_log("[INFO] 未检测到 MT5，请安装 MetaTrader 5")
            
            self.refresh_mt5_btn.setEnabled(True)
            self.refresh_mt5_btn.setText("[REFRESH] 刷新 MT5")
        except Exception as e:
            self.append_log(f"[ERROR] MT5 检测失败: {e}")
            import traceback
            traceback.print_exc()
    
    def auto_fetch_symbols(self, mt5_path: str):
        """自动获取品种列表（后台执行）"""
        self.append_log(f"[STARTUP] 自动获取品种列表中...")
        self.fetch_worker = SymbolFetchWorker(mt5_path)
        self.fetch_worker.finished_signal.connect(self.on_symbols_fetched)
        self.fetch_worker.error_signal.connect(self.on_fetch_error)
        self.fetch_worker.start()
        
        # 备选方案：如果 20 秒后还没有获取到品种，直接检查是否可以自动启动
        from PyQt5.QtCore import QTimer
        QTimer.singleShot(20000, lambda: self.check_auto_start())
    
    def load_saved_config(self):
        """加载已保存的配置"""
        # 加载已选中的品种
        saved_symbols = self.config_manager.get("selected_symbols", [])
        if saved_symbols:
            self.append_log(f"[OK] 已加载上次配置：{len(saved_symbols)} 个品种")
            # 保存下来，等获取品种列表后自动选中
            self.saved_symbols_for_restore = saved_symbols
        else:
            self.saved_symbols_for_restore = []
    
    def check_auto_start(self):
        """检查是否满足自动启动条件"""
        saved_path = self.config_manager.get("mt5_path", "")
        saved_ws = self.config_manager.get("ws_uri", "")
        saved_symbols = self.config_manager.get("selected_symbols", [])
        
        # 三项配置都完整
        if saved_path and saved_ws and saved_symbols:
            self.append_log("[OK] 检测到完整配置，5 秒后自动启动推送...")
            
            # 延迟 5 秒启动（给状态检测留出时间）
            from PyQt5.QtCore import QTimer
            QTimer.singleShot(5000, self.auto_start_push)
        else:
            missing = []
            if not saved_path:
                missing.append("MT5 路径")
            if not saved_ws:
                missing.append("Server 地址")
            if not saved_symbols:
                missing.append("推送品种")
            self.append_log("[INFO] 检测到完整配置，缺少: {', '.join(missing)}，请手动配置后启动")
    
    def auto_start_push(self):
        """自动启动推送"""
        # 直接使用配置文件中的品种，而不是依赖 UI 选中状态
        saved_symbols = self.config_manager.get("selected_symbols", [])
        if not saved_symbols:
            self.append_log("[WARN] 自动启动失败：没有保存的推送品种")
            return
        
        self.append_log(f"[STARTUP] 自动启动推送中... ({len(saved_symbols)} 个品种)")
        
        # 确保 UI 上的品种也被选中（视觉效果）
        for i in range(self.symbol_list.count()):
            item = self.symbol_list.item(i)
            if item.text() in saved_symbols:
                item.setSelected(True)
        
        self.on_start()
    
    def update_ws_status(self, status_info: dict):
        """🔧 更新 WebSocket 连接状态显示（同时更新 Server 状态标签）"""
        connected = status_info.get('connected', False)
        reconnect_count = status_info.get('reconnect_count', 0)
        message = status_info.get('message', '未知')
        error_code = status_info.get('error_code', '')
        
        # 更新 Server 状态标签（根据不同情况显示详细状态）
        if connected:
            self.server_status_label.setText("  Server: ✅ 在线")
            self.server_status_label.setStyleSheet("QLabel { background-color: #1a472a; color: #00ff00; padding: 5px; border-radius: 3px; font-weight: bold; }")
        elif error_code == '4001':
            # 4001 错误：重复连接被拒绝
            self.server_status_label.setText("  Server: ⚠️ 重复连接")
            self.server_status_label.setStyleSheet("QLabel { background-color: #4a3f1a; color: #ffaa00; padding: 5px; border-radius: 3px; font-weight: bold; }")
        elif "ConnectionRefusedError" in message or "连接被拒绝" in message:
            # 连接被拒绝：可能是 Server 未启动或端口未开放
            self.server_status_label.setText("  Server: ❌ 未启动")
            self.server_status_label.setStyleSheet("QLabel { background-color: #4a1a1a; color: #ff4444; padding: 5px; border-radius: 3px; font-weight: bold; }")
        elif "ping timeout" in message or "keepalive" in message:
            # 心跳超时：Server 可能崩溃或网络中断
            self.server_status_label.setText("  Server: ❌ 连接中断")
            self.server_status_label.setStyleSheet("QLabel { background-color: #4a1a1a; color: #ff4444; padding: 5px; border-radius: 3px; font-weight: bold; }")
        else:
            self.server_status_label.setText("  Server: ⚡ 离线")
            self.server_status_label.setStyleSheet("QLabel { background-color: #444; color: #ff8800; padding: 5px; border-radius: 3px; }")
        
        # 更新 WebSocket 状态标签
        if connected:
            # 已连接状态 - 绿色
            self.ws_status_label.setText(f"  WS: [OK] 已连接")
            self.ws_status_label.setStyleSheet("QLabel { background-color: #1a472a; color: #00ff00; padding: 5px; border-radius: 3px; font-weight: bold; }")
        else:
            # 未连接状态 - 根据情况显示不同颜色
            if reconnect_count > 0:
                # 重连中 - 黄色
                self.ws_status_label.setText(f"  WS: [RETRY] 重连中 ({reconnect_count}次)")
                self.ws_status_label.setStyleSheet("QLabel { background-color: #4a3f1a; color: #ffaa00; padding: 5px; border-radius: 3px; font-weight: bold; }")
            elif message == '已停止':
                # 已停止 - 灰色
                self.ws_status_label.setText(f"  WS: [STOPPED] 已停止")
                self.ws_status_label.setStyleSheet("QLabel { background-color: #444; color: #aaaaaa; padding: 5px; border-radius: 3px; }")
            elif error_code == '4001':
                # 重复连接 - 橙色
                self.ws_status_label.setText(f"  WS: [4001] 已存在活跃连接")
                self.ws_status_label.setStyleSheet("QLabel { background-color: #5a4a0a; color: #ffcc00; padding: 5px; border-radius: 3px; font-weight: bold; }")
            else:
                # 错误/失败 - 红色
                self.ws_status_label.setText(f"  WS: [ERROR] {message}")
                self.ws_status_label.setStyleSheet("QLabel { background-color: #4a1a1a; color: #ff4444; padding: 5px; border-radius: 3px; font-weight: bold; }")
    
    def save_current_config(self):
        """保存当前配置"""
        import re
            
        # 保存 MT5 路径
        selected_text = self.mt5_combo.currentText()
        # 从显示文本中提取实际路径（格式：“名称 (路径)”）
        match = re.search(r'\((.+?)\)$', selected_text)
        if match:
            mt5_path = match.group(1)
        else:
            mt5_path = selected_text
            
        self.append_log(f"[SAVE] 保存配置: MT5路径={mt5_path}")
        self.config_manager.set("mt5_path", mt5_path)
        self.config_manager.set("ws_uri", self.ws_input.toPlainText())
        # 固定 1 秒间隔，无需保存
            
        # 保存选中的品种
        selected_symbols = [item.text() for item in self.symbol_list.selectedItems()]
        self.config_manager.set("selected_symbols", selected_symbols)
            
        self.append_log("[OK] 配置已自动保存")

    def on_save_config(self):
        """手动保存当前配置"""
        # 保存 WS 地址
        ws_uri = self.ws_input.toPlainText().strip()
        if ws_uri:
            self.config_manager.set("ws_uri", ws_uri)
            self.append_log("[OK] WS 地址已保存")
        
        # 保存 MT5 路径
        selected_text = self.mt5_combo.currentText()
        if '(' in selected_text and ')' in selected_text:
            mt5_path = selected_text.split('(')[-1].rstrip(')')
        else:
            mt5_path = selected_text
        if mt5_path:
            self.config_manager.set("mt5_path", mt5_path)
            self.append_log("[OK] MT5 路径已保存")
        
        # 保存选中品种
        selected_symbols = [item.text() for item in self.symbol_list.selectedItems()]
        if selected_symbols:
            self.config_manager.set("selected_symbols", selected_symbols)
            self.append_log(f"[OK] 已保存 {len(selected_symbols)} 个品种")
        
        self.append_log("[OK] ✅ 配置已保存到 config.json")
        QMessageBox.information(self, "成功", "配置已保存！")

    def on_fetch_symbols(self):
        """从 MT5 自动获取品种列表"""
        # 从下拉框获取路径
        selected_text = self.mt5_combo.currentText()
        if '(' in selected_text and ')' in selected_text:
            mt5_path = selected_text.split('(')[-1].rstrip(')')
        else:
            mt5_path = selected_text
        
        if not mt5_path:
            QMessageBox.warning(self, "提示", "请先选择或输入 MT5 路径！")
            return
        
        self.append_log("[INFO] 正在从 MT5 获取品种列表...")
        self.fetch_symbols_btn.setEnabled(False)
        self.fetch_symbols_btn.setText("[FETCHING] 获取中...")
        
        self.fetch_worker = SymbolFetchWorker(mt5_path)
        self.fetch_worker.finished_signal.connect(self.on_symbols_fetched)
        self.fetch_worker.error_signal.connect(self.on_fetch_error)
        self.fetch_worker.start()
    
    def on_symbols_fetched(self, symbols: list):
        """品种列表获取成功"""
        self.symbol_list.clear()
        self.symbol_list.addItems(symbols)
        
        # 🔧 修复：先加载保存的配置，不要默认选中常见品种
        # 因为默认选中会触发 on_symbols_selection_changed，导致配置被错误覆盖
        saved_symbols = self.config_manager.get("selected_symbols", [])
        if saved_symbols:
            self.append_log(f"[RESTORE] 恢复上次选中的 {len(saved_symbols)} 个品种")
            for i in range(self.symbol_list.count()):
                item = self.symbol_list.item(i)
                if item.text() in saved_symbols:
                    item.setSelected(True)
        else:
            self.append_log("[INFO] 没有保存的品种配置，请手动勾选")
        
        self.append_log(f"[OK] 成功获取 {len(symbols)} 个品种")
        
        # 更新品种计数
        self.update_symbol_count()
        
        # 如果品种过多，给出提示
        if len(symbols) > 100:
            self.append_log(f"[WARN] 品种数量较多 ({len(symbols)} 个)，建议使用搜索框快速定位")
        
        self.fetch_symbols_btn.setEnabled(True)
        self.fetch_symbols_btn.setText("[FETCH] 从 MT5 自动获取品种列表")
        
        # 检查是否可以自动启动
        self.check_auto_start()
    
    def on_fetch_error(self, error_msg: str):
        """品种列表获取失败"""
        self.append_log(f"[ERROR] {error_msg}")
        QMessageBox.warning(self, "错误", error_msg)
        self.fetch_symbols_btn.setEnabled(True)
        self.fetch_symbols_btn.setText("[FETCH] 从 MT5 自动获取品种列表")

    def on_start(self):
        """连接服务（MCP拉取模式）"""
        # QuantDinger 拉取模式：按需获取品种，不需要预先选择
        selected_symbols = [item.text() for item in self.symbol_list.selectedItems()]
        
        # 从下拉框获取路径
        selected_text = self.mt5_combo.currentText()
        import re
        match = re.search(r'\((.+?)\)$', selected_text)
        if match:
            mt5_path = match.group(1)
        else:
            mt5_path = selected_text
        
        self.append_log(f"[INFO] 连接服务: MT5={os.path.basename(mt5_path)}, Server={self.ws_input.toPlainText()}")

        config = {
            "mt5_path": mt5_path,
            "ws_uri": self.ws_input.toPlainText(),
            "symbols": selected_symbols
        }
        
        # 自动保存配置
        self.save_current_config()

        self.worker = PushWorker(config)
        self.worker.log_signal.connect(self.append_log)
        #  修改：使用新的 update_ws_status 方法处理详细状态
        self.worker.status_signal.connect(self.update_ws_status)
        self.worker.start()
        
        # 更新按钮状态
        self.start_btn.setEnabled(False)
        self.start_btn.setText("🔴 采集中...")
        self.start_btn.setStyleSheet("QPushButton { background-color: #5a2d2d; border: 1px solid #a44; color: #fff; }")
        self.stop_btn.setEnabled(True)
        self.stop_btn.setText("⏹ 停止采集")
        self.stop_btn.setStyleSheet("QPushButton { background-color: #2d5a3d; border: 1px solid #4a8; }")
        
        # 更新 WS 状态标签
        self.ws_status_label.setText(" WS: 已连接")
        self.ws_status_label.setStyleSheet("QLabel { background-color: #2d4a3d; color: #00ff00; padding: 5px 10px; border-radius: 3px; }")
        
        self.append_log("[STARTUP] ✅ MCP 服务已连接")

    def on_stop(self):
        if self.worker:
            self.worker.stop()
            self.worker.wait()
        
        # 恢复按钮状态
        self.start_btn.setEnabled(True)
        self.start_btn.setText("连接服务")
        self.start_btn.setStyleSheet("")
        self.stop_btn.setEnabled(False)
        self.stop_btn.setText("停止")
        self.stop_btn.setStyleSheet("")
        
        # 恢复 WS 状态标签
        self.ws_status_label.setText(" WS: 未启动")
        self.ws_status_label.setStyleSheet("QLabel { background-color: #4a2d2d; color: #fc0; padding: 5px 10px; border-radius: 3px; }")
        
        self.append_log("[STOP] ✅ 采集任务已停止")
