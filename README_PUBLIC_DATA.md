# 📊 Observer 公共数据推送功能实现说明

## ✅ 已实现的功能

### 1. 市场深度（DOM）
- **数据来源**: MT5 `market_book_get()`
- **更新频率**: 每次推送都获取（实时性要求高）
- **状态**: ✅ 正常工作

### 2. 经济日历
- **数据来源**: ForexFactory XML API（从 Desktop 复制）
- **更新频率**: 每 30 分钟（可配置）
- **代码来源**: `AI_Trading_Monitor_Desktop/src/services/economic_calendar.py`
- **状态**: ✅ 已实现

### 3. RSS 新闻
- **数据来源**: 5个财经新闻源（MarketWatch, ForexLive, FXStreet, Kitco, YahooFinance）
- **更新频率**: 每 10 分钟（可配置）
- **代码来源**: `AI_Trading_Monitor_Desktop/src/infra/news_spider_driver_v2.py`
- **状态**: ✅ 已实现

---

## 🔧 配置说明

### config.json 新增字段

```json
{
  "news_api_key": "",                    // NewsAPI Key（可选）
  "enable_news_analysis": true,          // 是否启用新闻分析
  "calendar_update_interval": 1800,      // 经济日历更新间隔（秒）
  "news_update_interval": 600            // RSS新闻更新间隔（秒）
}
```

### 配置项说明

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `news_api_key` | `""` | NewsAPI Key，从 https://newsapi.org 免费获取（可选） |
| `enable_news_analysis` | `true` | 是否启用新闻分析功能 |
| `calendar_update_interval` | `1800` | 经济日历更新间隔（30分钟），单位：秒 |
| `news_update_interval` | `600` | RSS新闻更新间隔（10分钟），单位：秒 |

---

## 📁 新增文件

### 1. `src/collector/public_data_fetcher.py` (210行)

**功能**:
- `fetch_economic_calendar()` - 抓取经济日历
- `fetch_rss_news()` - 抓取 RSS 新闻
- `_parse_forexfactory_xml()` - 解析 ForexFactory XML
- `_fetch_single_rss()` - 抓取单个 RSS 源

**特点**:
- 完全从 Desktop 复制的代码
- 支持多个 URL 降级（提高成功率）
- 关键词过滤（黄金/外汇相关）
- 去重处理

---

## 🚀 使用方法

### 1. 配置 NewsAPI Key（可选）

如果您想使用 NewsAPI 获取更多新闻：

1. 访问 https://newsapi.org 注册账号
2. 获取免费的 API Key
3. 编辑 `src/config.json`：
   ```json
   {
     "news_api_key": "your_api_key_here"
   }
   ```

### 2. 调整更新频率

如果需要更频繁的更新：

```json
{
  "calendar_update_interval": 900,   // 改为 15 分钟
  "news_update_interval": 300        // 改为 5 分钟
}
```

### 3. 重启 Observer

```powershell
# 停止当前 Observer
Stop-Process -Name python -Force

# 清理缓存
Remove-Item -Recurse -Force src\__pycache__

# 重新启动
cd "d:\www\workai\AI_Trading_Monitor\AI_Trading_Monitor_MT5_Observer"
Start-Process python -ArgumentList "src/main.py" -WorkingDirectory "src"
```

---

## 📊 数据推送格式

Observer 通过 WebSocket 推送的完整数据结构：

```json
{
  "type": "public_market_data",
  "symbol": "XAUUSD.c",
  "timestamp": 1715049600.123,
  
  // K线数据
  "klines": {
    "M5": [...],
    "M15": [...],
    "H1": [...],
    "H4": [...],
    "D1": [...]
  },
  
  // 技术指标
  "indicators": {
    "current_price": 4680.66,
    "bid": 4680.60,
    "ask": 4680.72,
    "spread": 0.12,
    "rsi_14": 27.14,
    "macd": {...},
    "bollinger": {...},
    ...
  },
  
  // 市场深度（DOM）
  "market_depth": {
    "symbol": "XAUUSD.c",
    "bids": [
      {"price": 4680.60, "volume": 150},
      ...
    ],
    "asks": [
      {"price": 4680.72, "volume": 180},
      ...
    ],
    "spread": 0.12,
    "bid_ask_ratio": 0.833
  },
  
  // 经济日历
  "economic_calendar": [
    {
      "date": "20260507",
      "time": "20:30",
      "title": "Non-Farm Payrolls",
      "currency": "USD",
      "impact": "high",
      "forecast": "200K",
      "previous": "180K"
    },
    ...
  ],
  
  // RSS 新闻
  "news_rss": [
    {
      "title": "Gold Prices Surge Amid Inflation Concerns",
      "description": "Gold futures rose as investors...",
      "pubDate": "Wed, 07 May 2026 02:00:00 GMT",
      "source": "MarketWatch",
      "url": "https://..."
    },
    ...
  ]
}
```

---

## 🔍 验证方法

### 1. 查看 Server 日志

```powershell
Get-Content "d:\www\workai\AI_Trading_Monitor\AI_Trading_Monitor_Server\logs\server_20260507.log" -Tail 50 -Encoding UTF8 | Select-String "公共行情"
```

应该看到类似输出：
```
📡 [公共行情] XAUUSD.c | Price=4680.66 | RSI=27.14 | ... | DOM=✅ | Calendar=✅ | News=✅
```

### 2. 检查 Observer UI 日志

在 Observer UI 的日志窗口中，应该看到：
```
📅 [经济日历] 开始抓取 | date=2026-05-07
✅ [经济日历] 抓取成功 | count=5 | source=http://nfs.faireconomy.media/ff_calendar_thisweek.xml
📰 [RSS新闻] 开始抓取 | limit=5
✅ [RSS新闻] 抓取成功 | count=5
```

---

## ⚠️ 注意事项

### 1. 网络问题

- ForexFactory 可能需要科学上网才能访问
- RSS 新闻源大部分是国际网站，可能需要代理

### 2. 性能影响

- 经济日历和 RSS 新闻使用缓存机制，不会每次都抓取
- 首次抓取可能需要 5-10 秒
- 后续使用缓存，几乎无延迟

### 3. 数据质量

- **市场深度**: 取决于经纪商是否支持 DOM 数据
- **经济日历**: ForexFactory 是最权威的来源之一
- **RSS 新闻**: 5个来源并发抓取，去重后返回最相关的

---

## 🎯 与 Desktop 的对比

| 功能 | Desktop | Observer | 说明 |
|------|---------|----------|------|
| 经济日历 | ✅ MCP工具 | ✅ 主动推送 | Observer 直接抓取，不依赖 Desktop |
| RSS 新闻 | ✅ MCP工具 | ✅ 主动推送 | Observer 直接抓取，不依赖 Desktop |
| 市场深度 | ✅ MCP工具 | ✅ 主动推送 | Observer 直接从 MT5 获取 |
| K线数据 | ✅ MCP工具 | ✅ 主动推送 | Observer 直接从 MT5 获取 |
| 技术指标 | ❌ 无 | ✅ 主动推送 | Observer 本地计算 |

**优势**:
- Observer 独立运行，不依赖 Desktop
- 减少 Server 到 Desktop 的 MCP 调用次数
- 降低整体系统延迟

---

## 📞 故障排查

### 问题 1: 经济日历返回空数据

**原因**: 
- 网络连接问题
- ForexFactory 服务器暂时不可用

**解决**:
- 检查网络连接
- 等待几分钟后重试
- 查看日志中的错误信息

### 问题 2: RSS 新闻返回空数据

**原因**:
- 所有 RSS 源都无法访问
- 关键词过滤太严格

**解决**:
- 检查网络连接
- 临时禁用关键词过滤（修改 `public_data_fetcher.py`）
- 添加更多 RSS 源

### 问题 3: 推送延迟过大

**原因**:
- 首次抓取经济日历和新闻耗时较长

**解决**:
- 这是正常现象，后续会使用缓存
- 可以减小更新间隔，让缓存更早建立

---

## 🚀 未来优化方向

1. **智能缓存** - 根据时间自动判断是否需要更新
2. **多语言支持** - 支持中文新闻源
3. **情感分析** - 集成 FinBERT 进行新闻情感分析
4. **优先级队列** - 重要事件优先推送
5. **压缩传输** - 对大数据进行压缩

---

## 📝 代码来源说明

本实现完全从 Desktop 项目复制：

- `economic_calendar.py` → `public_data_fetcher.py` (经济日历部分)
- `news_spider_driver_v2.py` → `public_data_fetcher.py` (RSS 新闻部分)

所有核心逻辑、URL、关键词过滤都与 Desktop 保持一致，确保数据质量。
