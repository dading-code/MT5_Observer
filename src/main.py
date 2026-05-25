import sys
import os

# 禁用 Python 输出缓冲
os.environ['PYTHONUNBUFFERED'] = '1'

# 确保 src 目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("MT5 Observer 正在启动...")

from PyQt5.QtWidgets import QApplication
from ui.main_window import MainWindow

def main():
    try:
        print("创建 QApplication...")
        app = QApplication(sys.argv)
        
        print("创建 MainWindow...")
        window = MainWindow()
        
        print("显示窗口...")
        window.show()
        
        print("MT5 Observer 启动成功！进入事件循环...")
        exit_code = app.exec_()
        
        print(f"MT5 Observer 退出，代码: {exit_code}")
        sys.exit(exit_code)
    except Exception as e:
        print(f"MT5 Observer 启动失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()