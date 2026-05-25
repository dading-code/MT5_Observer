# MT5 Observer 打包指南

## 📦 打包步骤

### 前置要求

1. **Python 环境**：确保已安装 Python 3.8+
2. **依赖包**：运行 `pip install -r requirements.txt`
3. **PyInstaller**：`pip install pyinstaller`
4. **Inno Setup 6**（可选，用于制作安装包）：
   - 下载地址：https://jrsoftware.org/isdl.php
   - 安装后确保 `ISCC.exe` 在系统路径中

### 方法一：仅打包可执行文件（快速）

```bash
build_exe.bat
```

这会在 `dist\MT5_Observer\` 目录生成可执行文件及其依赖。

### 方法二：完整打包（包含安装程序）

```bash
build_package.bat
```

这会：
1. 使用 PyInstaller 打包可执行文件
2. 使用 Inno Setup 制作 Windows 安装程序
3. 输出到 `output\MT5_Observer_Setup_v1.0.0.exe`

## 🚀 安装到新电脑

### 方式 A：使用安装程序（推荐）

1. 将 `output\MT5_Observer_Setup_v1.0.0.exe` 复制到新电脑
2. 双击运行安装程序
3. 按照向导完成安装
4. 安装完成后会自动启动

**特点：**
- ✅ 自动创建桌面快捷方式
- ✅ 自动注册卸载程序
- ✅ 支持覆盖安装（保留配置）
- ✅ 包含所有 Python 依赖

### 方式 B：直接复制文件夹

1. 将整个 `dist\MT5_Observer\` 文件夹复制到新电脑
2. 双击运行 `MT5_Observer.exe`

**特点：**
- ✅ 无需安装
- ✅ 绿色便携
- ❌ 需要手动创建快捷方式

## ⚙️ 配置说明

首次运行时，Observer 会：
1. 检测 MT5 安装路径
2. 连接到配置的 Server 地址（默认：`ws://localhost:8000`）
3. 用户可在 UI 界面修改 Server 地址

配置文件位置：
- 开发环境：`src/config.json`
- 安装后：`C:\Program Files\MT5 Observer\src\config.json`

## 🔧 常见问题

### Q: 打包后体积太大？
A: PyInstaller 会将 Python 环境和所有依赖打包进去，这是正常的。可以通过以下方式优化：
- 在 `observer.spec` 的 `excludes` 中添加不需要的库
- 使用 UPX 压缩（但可能影响启动速度）

### Q: 新电脑上无法连接 Server？
A: 检查以下几点：
1. Server 是否正常运行
2. 防火墙是否允许 Observer 访问网络
3. 在 UI 界面确认 Server 地址是否正确

### Q: 打包时提示缺少模块？
A: 在 `observer.spec` 的 `hiddenimports` 中添加缺失的模块名。

## 📝 版本更新

修改版本号：
1. 编辑 `installer\setup.iss`，修改 `MyAppVersion`
2. 重新运行 `build_package.bat`

## 🛡️ 注意事项

1. **不要删除 `_internal` 文件夹**：这是 PyInstaller 生成的依赖目录
2. **配置文件保护**：安装程序会保留用户的 `config.json`，避免覆盖安装时丢失配置
3. **管理员权限**：安装到 `Program Files` 需要管理员权限
