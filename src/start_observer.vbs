Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "D:\www\workai\qd-ai\MT5_Observer\src"
WshShell.Run "cmd /c set PYTHONIOENCODING=utf-8 & set PYTHONUNBUFFERED=1 & python -u start_no_gui.py", 0, False
