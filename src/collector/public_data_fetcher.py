"""
公共数据抓取器 - Observer 端专用
包含：
1. 经济日历（ForexFactory XML API）
2. RSS 新闻（多个财经新闻源）

代码来源：AI_Trading_Monitor_Desktop/src/services/economic_calendar.py
         AI_Trading_Monitor_Desktop/src/infra/news_spider_driver_v2.py
"""

import httpx
import xml.etree.ElementTree as ET
import feedparser
import asyncio
import logging
from typing import List, Dict, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class PublicDataFetcher:
    """公共数据抓取器（经济日历 + RSS 新闻）"""
    
    # ForexFactory XML URL（与 Desktop 保持一致）
    FOREXFACTORY_XML_URL = "https://www.forexfactory.com/ffcal_week_this.xml"
    
    # RSS 新闻源列表（从 Desktop 复制）
    RSS_FEEDS = [
        ("https://feeds.content.dowjones.io/public/rss/mw_realtimeheadlines", "MarketWatch"),
        ("https://www.forexlive.com/feed/news", "ForexLive"),
        ("https://www.fxstreet.com/rss/news", "FXStreet"),
        ("https://www.kitco.com/rss/", "Kitco"),
        ("https://finance.yahoo.com/news/rssindex", "YahooFinance"),
    ]
    
    # 关键词过滤（黄金/外汇相关）
    KEYWORDS = ["gold", "xau", "forex", "fx", "dollar", "fed", "rate", "inflation", "cpi", "ncp"]
    
    def __init__(self, news_api_key: str = ""):
        """
        初始化抓取器
        
        Args:
            news_api_key: NewsAPI Key（可选）
        """
        self.news_api_key = news_api_key
        
        # 🆕 自动检测系统代理配置
        import os
        import winreg
        
        # 方法 1: 检查环境变量
        self.http_proxy = os.getenv('HTTP_PROXY') or os.getenv('http_proxy')
        self.https_proxy = os.getenv('HTTPS_PROXY') or os.getenv('https_proxy')
        
        # 方法 2: 如果环境变量未设置，尝试从 Windows 注册表读取系统代理
        if not self.http_proxy and not self.https_proxy:
            try:
                # 读取 Windows 系统代理设置
                key = winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r'Software\Microsoft\Windows\CurrentVersion\Internet Settings'
                )
                proxy_enable, _ = winreg.QueryValueEx(key, 'ProxyEnable')
                
                if proxy_enable:
                    proxy_server, _ = winreg.QueryValueEx(key, 'ProxyServer')
                    # 格式通常是 "127.0.0.1:7897" 或 "http=127.0.0.1:7897;https=127.0.0.1:7897"
                    if '=' in proxy_server:
                        # 解析 http=xxx;https=xxx 格式
                        for part in proxy_server.split(';'):
                            if '=' in part:
                                proto, addr = part.split('=', 1)
                                if proto.lower() == 'http':
                                    self.http_proxy = f'http://{addr}'
                                elif proto.lower() == 'https':
                                    self.https_proxy = f'http://{addr}'
                    else:
                        # 简单格式 "127.0.0.1:7897"
                        self.http_proxy = f'http://{proxy_server}'
                        self.https_proxy = f'http://{proxy_server}'
                    
                    logger.info(f"🔑 [公共数据抓取器] 从系统设置检测到代理 | {proxy_server}")
                
                winreg.CloseKey(key)
            except Exception as e:
                logger.debug(f"ℹ️ [公共数据抓取器] 无法从注册表读取代理: {e}")
        
        # 打印最终配置
        if self.http_proxy or self.https_proxy:
            logger.info(f"🔑 [公共数据抓取器] 代理配置完成 | HTTP={self.http_proxy}, HTTPS={self.https_proxy}")
        else:
            logger.info("ℹ️ [公共数据抓取器] 未检测到代理配置，将使用直连")
    
    async def fetch_economic_calendar(self, target_date: Optional[str] = None) -> List[Dict]:
        """
        抓取经济日历事件（从 Desktop 复制）
        
        Args:
            target_date: 目标日期（YYYY-MM-DD），默认今天
            
        Returns:
            事件列表
        """
        try:
            target_date = target_date or datetime.now().strftime("%Y-%m-%d")
            logger.info(f"📅 [经济日历] 开始抓取 | date={target_date}")
            
            # 尝试多个 URL（与 Desktop 保持一致，CDN 优先）
            urls = [
                "https://nfs.faireconomy.media/ff_calendar_thisweek.xml",  # CDN 优先（最稳定）
                "http://www.forexfactory.com/ffcal_week_this.xml",  # HTTP（MQL4 EA 使用）
                "https://www.forexfactory.com/ffcal_week_this.xml"  # HTTPS 最后尝试
            ]
            
            # 🆕 使用浏览器级别的请求头（模拟真实浏览器，避免被封锁）
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "application/xml, text/xml, */*; q=0.01",
                "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
                # 🆕 移除 Accept-Encoding，让 httpx 自动处理压缩
                "Connection": "keep-alive",
                "Referer": "https://www.forexfactory.com/calendar",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache"
            }
            
            for url in urls:
                try:
                    # 🆕 将 __init__ 中检测到的代理注入环境变量（供 httpx 0.28+ 自动读取）
                    import os as _os
                    if self.http_proxy and not _os.getenv('HTTP_PROXY') and not _os.getenv('http_proxy'):
                        _os.environ['HTTP_PROXY'] = self.http_proxy
                    if self.https_proxy and not _os.getenv('HTTPS_PROXY') and not _os.getenv('https_proxy'):
                        _os.environ['HTTPS_PROXY'] = self.https_proxy
                    
                    if self.http_proxy or self.https_proxy:
                        logger.info(f"🔑 [经济日历] 使用代理 | HTTP={self.http_proxy}, HTTPS={self.https_proxy}")
                    
                    async with httpx.AsyncClient(
                        timeout=15,
                        follow_redirects=True,
                    ) as client:
                        response = await client.get(url, headers=headers)
                        
                        if response.status_code == 200:
                            # 🆕 调试：打印响应内容的前 200 字符
                            logger.debug(f"🔍 [经济日历] 响应内容预览: {response.text[:200]}")
                            
                            # 🔴 处理编码问题（ForexFactory 使用 windows-1252，与 Desktop 保持一致）
                            xml_content = response.text
                            if 'encoding="windows-1252"' in xml_content:
                                try:
                                    xml_bytes = response.content
                                    xml_content = xml_bytes.decode('windows-1252').encode('utf-8').decode('utf-8')
                                    logger.debug(f"🔧 [经济日历] 已转换编码: windows-1252 -> UTF-8")
                                except Exception as encode_err:
                                    logger.warning(f"⚠️ [经济日历] 编码转换失败: {encode_err}")
                            
                            events = self._parse_forexfactory_xml(xml_content, target_date)
                            if events:
                                logger.info(f"✅ [经济日历] 抓取成功 | count={len(events)} | source={url}")
                                return events
                        else:
                            logger.debug(f"⚠️ [经济日历] HTTP {response.status_code} | {url}")
                            
                except Exception as e:
                    logger.debug(f"⚠️ [经济日历] URL 失败 {url}: {e}")
                    logger.debug(f"   错误类型: {type(e).__name__}")
                    logger.debug(f"   错误详情: {str(e)}")
                    # 请求间隔，避免触发限流
                    await asyncio.sleep(1)
                    continue
            
            logger.warning("⚠️ [经济日历] 所有 URL 均失败 | 建议: 1)检查网络连接 2)配置VPN/代理 3)稍后重试")
            return []
            
        except Exception as e:
            logger.error(f"❌ [经济日历] 抓取失败: {e}", exc_info=True)
            return []
    
    @staticmethod
    def _normalize_date(date_str: str) -> str:
        """尝试将各种日期格式转换为 YYYYMMDD，失败返回空字符串"""
        if not date_str:
            return ""
        date_str = date_str.strip()
        formats = [
            "%m-%d-%Y", "%m/%d/%Y",
            "%Y-%m-%d", "%Y/%m/%d",
            "%d-%m-%Y", "%d/%m/%Y",
            "%b %d, %Y", "%B %d, %Y",
            "%d %b %Y", "%d %B %Y",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt).strftime("%Y%m%d")
            except ValueError:
                continue
        return ""

    def _parse_forexfactory_xml(self, xml_text: str, target_date: str) -> List[Dict]:
        """解析 ForexFactory XML"""
        try:
            root = ET.fromstring(xml_text)
            events = []
            
            target_normalized = target_date.replace("-", "")
            logger.debug(f"🔍 [经济日历] 目标日期: {target_date} (归一化: {target_normalized})")
            
            all_dates = set()
            for event in root.findall(".//event"):
                try:
                    date_str = event.findtext("date", "")
                    all_dates.add(date_str)
                    
                    normalized = self._normalize_date(date_str)
                    if not normalized or normalized != target_normalized:
                        continue
                    
                    time_str = event.findtext("time", "")
                    title = event.findtext("title", "")
                    currency = event.findtext("country", "")
                    impact = event.findtext("impact", "")
                    
                    events.append({
                        "date": target_date,
                        "time": time_str,
                        "datetime": f"{target_date} {time_str}",
                        "title": title,
                        "currency": currency,
                        "impact": impact.lower() if impact else "",
                        "forecast": event.findtext("estimate", ""),
                        "previous": event.findtext("previous", ""),
                        "actual": event.findtext("actual", ""),
                    })
                except Exception:
                    continue
            
            logger.debug(f"🔍 [经济日历] XML 中所有原始日期: {sorted(all_dates)}")
            logger.info(f"✅ [经济日历] 匹配到 {len(events)} 条今日事件")
            
            return events
            
        except Exception as e:
            logger.error(f"❌ [经济日历] XML 解析失败: {e}")
            return []
    
    async def fetch_rss_news(self, limit: int = 20) -> List[Dict]:
        """
        抓取 RSS 新闻（从 Desktop 复制）
        
        Args:
            limit: 最大返回数量
            
        Returns:
            新闻列表
        """
        try:
            logger.info(f"📰 [RSS新闻] 开始抓取 | limit={limit}")
            
            # 并发抓取所有 RSS 源
            tasks = [
                self._fetch_single_rss(url, source_name)
                for url, source_name in self.RSS_FEEDS
            ]
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # 合并结果
            all_news = []
            for result in results:
                if isinstance(result, list):
                    all_news.extend(result)
            
            # 去重（基于标题）
            seen_titles = set()
            unique_news = []
            for news in all_news:
                title = news.get("title", "")
                if title and title not in seen_titles:
                    seen_titles.add(title)
                    unique_news.append(news)
            
            # 限制数量
            unique_news = unique_news[:limit]
            
            logger.info(f"✅ [RSS新闻] 抓取成功 | count={len(unique_news)}")
            return unique_news
            
        except Exception as e:
            logger.error(f"❌ [RSS新闻] 抓取失败: {e}", exc_info=True)
            return []
    
    async def _fetch_single_rss(self, url: str, source_name: str) -> List[Dict]:
        """抓取单个 RSS 源"""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url)
                if response.status_code != 200:
                    return []
                
                feed = feedparser.parse(response.text)
                items = []
                
                for entry in feed.entries[:8]:  # 每个源最多取 8 条
                    title = entry.get("title", "")
                    summary = entry.get("summary", "")[:200]
                    link = entry.get("link", "")
                    pub = entry.get("published", "")
                    
                    # 关键词过滤
                    combined = (title + " " + summary).lower()
                    if any(kw in combined for kw in self.KEYWORDS):
                        items.append({
                            "title": title,
                            "description": summary,
                            "pubDate": pub,
                            "source": source_name,
                            "url": link,
                        })
                
                return items
                
        except Exception as e:
            logger.debug(f"⚠️ RSS 抓取失败 {source_name}: {e}")
            return []
