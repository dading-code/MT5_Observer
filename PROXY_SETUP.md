# 经济日历抓取 - 网络配置指南

## 问题说明

ForexFactory（外汇工厂）的网站在中国大陆通常**无法直接访问**，需要配置 VPN 或代理才能抓取经济日历数据。

## 解决方案

### 方案 1：使用系统代理（推荐）

如果您已经安装了 VPN/代理软件（如 Clash、V2Ray、Shadowsocks 等），Observer 会自动检测并使用系统代理。

#### 步骤：

1. **启动您的 VPN/代理软件**
   - 确保代理已开启
   - 记录代理端口（通常是 7890、10809 等）

2. **设置环境变量**

   在启动 Observer 之前，设置以下环境变量：

   ```powershell
   # PowerShell
   $env:HTTP_PROXY = "http://127.0.0.1:7890"
   $env:HTTPS_PROXY = "http://127.0.0.1:7890"
   
   # 然后启动 Observer
   cd "d:\www\workai\AI_Trading_Monitor\AI_Trading_Monitor_MT5_Observer"
   python src/main.py
   ```

   或者在 CMD 中：

   ```cmd
   set HTTP_PROXY=http://127.0.0.1:7890
   set HTTPS_PROXY=http://127.0.0.1:7890
   
   cd d:\www\workai\AI_Trading_Monitor\AI_Trading_Monitor_MT5_Observer
   python src/main.py
   ```

3. **验证代理是否生效**

   查看 Observer 日志，应该看到：
   ```
   🔑 [经济日历] 使用代理 | HTTP=http://127.0.0.1:7890, HTTPS=http://127.0.0.1:7890
   ✅ [经济日历] 抓取成功 | count=XX | source=https://www.forexfactory.com/ffcal_week_this.xml
   ```

### 方案 2：永久配置环境变量

如果您希望每次启动都自动使用代理，可以永久设置环境变量：

#### Windows 系统设置：

1. 右键点击"此电脑" → "属性" → "高级系统设置"
2. 点击"环境变量"
3. 在"用户变量"或"系统变量"中添加：
   - 变量名：`HTTP_PROXY`
   - 变量值：`http://127.0.0.1:7890`（根据您的代理端口修改）
   
   - 变量名：`HTTPS_PROXY`
   - 变量值：`http://127.0.0.1:7890`

4. 重启 Observer 使配置生效

### 方案 3：不使用代理（如果网络允许）

如果您的网络可以直接访问 ForexFactory，Observer 会尝试直连。

常见可直连的情况：
- 使用海外服务器
- 某些企业网络已解锁相关网站
- 使用特殊 DNS 配置

## 常见问题

### Q1: 如何知道我的代理端口是多少？

不同代理软件的默认端口：
- **Clash**: 7890
- **V2Ray**: 10809
- **Shadowsocks**: 1080
- **Trojan**: 1080

您可以在代理软件的设置界面查看具体端口。

### Q2: 代理设置了但还是失败？

检查以下几点：
1. 代理软件是否正常运行
2. 代理模式是否为"全局模式"或"规则模式"（包含 forexfactory.com）
3. 防火墙是否阻止了 Observer 访问代理
4. 尝试在浏览器中访问 `https://www.forexfactory.com/calendar` 确认代理有效

### Q3: 没有 VPN 怎么办？

经济日历是**可选功能**，不影响核心交易功能：
- ✅ K线数据推送正常
- ✅ 技术指标计算正常
- ✅ RSS 新闻抓取正常
- ⚠️ 经济日历暂时不可用

您可以：
1. 稍后配置 VPN 再启用
2. 手动查看 ForexFactory 网站获取重要事件
3. 关注 Server 端的其他新闻源

## 技术细节

Observer 使用的 URL 列表（按优先级）：
1. `https://www.forexfactory.com/ffcal_week_this.xml` （主站，最稳定）
2. `http://nfs.faireconomy.media/ff_calendar_thisweek.xml` （CDN 备用）
3. `https://nfs.faireconomy.media/ff_calendar_thisweek.xml` （CDN HTTPS）

请求头模拟 Chrome 浏览器，避免被反爬机制封锁。

## 联系支持

如果以上方案都无法解决，请检查：
- Observer 日志中的详细错误信息
- 网络连接状态
- 代理软件配置

---

**最后更新**: 2026-05-07
