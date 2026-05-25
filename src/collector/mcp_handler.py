"""
 Observer MCP 请求处理器
用于处理 Server 端发送的 MCP 工具调用请求

功能：
1. 接收 Server 的 MCP 请求
2. 根据工具名称执行相应的数据采集
3. 返回结果给 Server

移植自 Desktop 端的 AgentExecutor，完整支持所有 MCP 工具
"""
import asyncio
import logging
import time
import os
from typing import Dict, Any, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


#  异步 MT5 调用辅助函数
async def async_copy_rates_from_pos(symbol: str, timeframe, start_pos: int, count: int):
    """
    🏥 异步执行 MT5 copy_rates_from_pos，避免阻塞事件循环
    """
    import MetaTrader5 as mt5_lib
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        None, 
        mt5_lib.copy_rates_from_pos, 
        symbol, 
        timeframe, 
        start_pos, 
        count
    )


async def async_ensure_mt5_initialized(timeout: float = 5.0, path: str = None) -> bool:
    """
    异步确保 MT5 已初始化。若 DataPusher 已连接则直接复用，避免无 path 重复 initialize 失败。
    """
    import MetaTrader5 as mt5_lib
    loop = asyncio.get_running_loop()

    def _init_or_reuse() -> bool:
        if mt5_lib.terminal_info() is not None:
            return True
        init_path = path or os.environ.get("MT5_TERMINAL_PATH", "")
        if init_path and os.path.exists(init_path):
            return bool(mt5_lib.initialize(path=init_path, timeout=int(timeout * 1000)))
        return bool(mt5_lib.initialize(timeout=int(timeout * 1000)))

    try:
        return await asyncio.wait_for(
            loop.run_in_executor(None, _init_or_reuse),
            timeout=timeout + 1.0,
        )
    except (asyncio.TimeoutError, Exception) as e:
        logger.warning(f"⏰ MT5 初始化超时或失败: {e}")
        return False


_OBSERVER_TF_MAP = None


def _get_tf_map():
    global _OBSERVER_TF_MAP
    if _OBSERVER_TF_MAP is None:
        import MetaTrader5 as mt5_lib
        _OBSERVER_TF_MAP = {
            "M1": mt5_lib.TIMEFRAME_M1, "M5": mt5_lib.TIMEFRAME_M5,
            "M15": mt5_lib.TIMEFRAME_M15, "M30": mt5_lib.TIMEFRAME_M30,
            "H1": mt5_lib.TIMEFRAME_H1, "H4": mt5_lib.TIMEFRAME_H4,
            "D1": mt5_lib.TIMEFRAME_D1, "W1": mt5_lib.TIMEFRAME_W1,
            "MN": mt5_lib.TIMEFRAME_MN1,
            # QuantDinger 周期别名
            "1m": mt5_lib.TIMEFRAME_M1, "1M": mt5_lib.TIMEFRAME_M1,
            "5m": mt5_lib.TIMEFRAME_M5, "5M": mt5_lib.TIMEFRAME_M5,
            "15m": mt5_lib.TIMEFRAME_M15, "15M": mt5_lib.TIMEFRAME_M15,
            "30m": mt5_lib.TIMEFRAME_M30, "30M": mt5_lib.TIMEFRAME_M30,
            "1H": mt5_lib.TIMEFRAME_H1, "1h": mt5_lib.TIMEFRAME_H1,
            "4H": mt5_lib.TIMEFRAME_H4, "4h": mt5_lib.TIMEFRAME_H4,
            "1D": mt5_lib.TIMEFRAME_D1, "1d": mt5_lib.TIMEFRAME_D1,
            "1W": mt5_lib.TIMEFRAME_W1, "1w": mt5_lib.TIMEFRAME_W1,
        }
    return _OBSERVER_TF_MAP


class ObserverMCPHandler:
    """Observer MCP 请求处理器 - 完整移植自 Desktop 端的 AgentExecutor"""
    
    def __init__(self, connector, symbols: list):
        """
        Args:
            connector: MT5 连接器实例
            symbols: 监控的品种列表
        """
        self.connector = connector
        self.symbols = symbols
        
        logger.info(f"✅ [MCP处理器] 初始化完成，支持 12 个 MCP 工具")

    async def _ensure_mt5_ready(self) -> bool:
        """优先复用 DataPusher 启动时已建立的 MT5 连接。"""
        if self.connector and getattr(self.connector, "is_initialized", False):
            return True
        mt5_path = ""
        if self.connector:
            mt5_path = getattr(self.connector, "last_mt5_path", "") or ""
        return await async_ensure_mt5_initialized(path=mt5_path or None)

    def _resolve_mt5_symbol(self, symbol: str) -> str:
        """将请求符号解析为 MT5 终端可用名称（如 XAUUSD -> XAUUSD.c）。"""
        import MetaTrader5 as mt5_lib

        raw = str(symbol or "").strip()
        if not raw:
            return raw

        candidates = [raw]
        if "." not in raw:
            candidates.append(f"{raw}.c")
        for s in self.symbols or []:
            if s.upper().startswith(raw.upper()) and s not in candidates:
                candidates.append(s)

        for candidate in candidates:
            info = mt5_lib.symbol_info(candidate)
            if info is not None:
                if not info.visible:
                    mt5_lib.symbol_select(candidate, True)
                return candidate
        return raw
    
    def _normalize_tool_request(self, tool_name: str, params: Dict[str, Any]) -> tuple:
        """将 Server 端工具名/参数映射为 Observer 内部实现。"""
        params = dict(params or {})
        aliases = {
            "get_symbol_price": "get_market_data",
            "get_kline_data": "get_ohlc_data",
            "get_positions": "get_open_positions",
        }
        tool_name = aliases.get(tool_name, tool_name)

        if tool_name == "get_market_data" and "data_type" not in params:
            params["data_type"] = "tick"
        if tool_name == "get_ohlc_data":
            if "limit" in params and "count" not in params:
                params["count"] = params["limit"]
        return tool_name, params

    async def handle_mcp_request(self, tool_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        处理 MCP 请求 - 路由到具体的工具处理器
        
        Args:
            tool_name: 工具名称
            params: 工具参数
        
        Returns:
            工具执行结果
        """
        logger.info(f"️ [MCP请求] 收到请求: tool_name={tool_name}, params={params}")
        
        try:
            # 兼容 QuantDinger Server 旧版/新版工具名
            tool_name, params = self._normalize_tool_request(tool_name, params)

            # 路由到具体的工具处理器
            if tool_name == "get_kronos_history":
                return await self._get_kronos_history(params)
            elif tool_name == "get_account_info":
                return await self._get_account_info(params)
            elif tool_name == "get_open_positions":
                return await self._get_open_positions(params)
            elif tool_name == "get_ohlc_data":
                return await self._get_ohlc_data(params)
            elif tool_name == "get_market_data":
                return await self._get_market_data(params)
            elif tool_name == "get_trade_history":
                return await self._get_trade_history(params)
            elif tool_name == "get_tick_data":
                return await self._get_tick_data(params)
            elif tool_name == "get_economic_calendar":
                return await self._get_economic_calendar(params)
            elif tool_name == "get_news_rss":
                return await self._get_news_rss(params)
            elif tool_name == "get_market_depth":
                return await self._get_market_depth(params)
            elif tool_name == "search_market_intelligence":
                return await self._search_market_intelligence(params)
            elif tool_name == "check_impact_events":
                return await self._check_impact_events(params)
            elif tool_name == "execute_trade_intent":
                return await self._execute_trade_intent(params)
            else:
                logger.warning(f"️ [MCP请求] 未知工具: {tool_name}")
                return {
                    "success": False,
                    "error": f"Unknown tool: {tool_name}"
                }
            
        except Exception as e:
            logger.error(f"❌ [MCP请求] {tool_name} 执行失败: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e)
            }
    
    async def _get_kronos_history(self, params: dict) -> Dict[str, Any]:
        """
        🚀 Kronos 历史数据采集：从 MT5 获取指定时间段的 K 线并生成样本
        """
        import MetaTrader5 as mt5_lib
        
        symbol = params.get("symbol", "XAUUSD.c")
        days = params.get("days", 7)
        timeframe_str = params.get("timeframe", "M15")
        
        if not await self._ensure_mt5_ready():
            return {"success": False, "error": "MT5 initialization failed"}
            
        try:
            tf = _get_tf_map().get(timeframe_str, mt5_lib.TIMEFRAME_M15)
            date_from = datetime.now() - timedelta(days=days)
            
            # 获取 K 线数据
            rates = mt5_lib.copy_rates_range(symbol, tf, date_from, datetime.now())
            if rates is None or len(rates) == 0:
                logger.warning(f"⚠️ [Kronos] 未获取到K线数据 | {symbol} {timeframe_str} {days}天")
                return {"success": True, "data": {"samples": []}}
            
            # 🔄 v9.2【修改】返回原始K线数据，由Server端生成高质量样本
            klines = []
            for k in rates:
                klines.append({
                    "time": int(k['time']),
                    "open": float(k['open']),
                    "high": float(k['high']),
                    "low": float(k['low']),
                    "close": float(k['close']),
                    "volume": float(k['tick_volume']),  # MT5使用tick_volume
                    "symbol": symbol,
                    "timeframe": timeframe_str
                })
            
            logger.info(f"✅ [Kronos] 采集到 {len(klines)} 根K线 | {symbol} {timeframe_str} {days}天")
            return {"success": True, "data": {"samples": klines}}
        except Exception as e:
            logger.error(f"❌ Kronos 数据采集失败: {e}")
            return {"success": False, "error": str(e)}
    
    async def _get_account_info(self, params: dict) -> Dict[str, Any]:
        """
        👁️ 眼睛功能：获取账户物理状态
        
        🔴 v8.0【标准化】统一返回格式：{success, data, error}
        """
        import MetaTrader5 as mt5_lib
        
        if not await self._ensure_mt5_ready():
            return {
                "success": False,
                "error": "MT5 initialization failed"
            }
            
        try:
            info = mt5_lib.account_info()
            if not info:
                return {
                    "success": False,
                    "error": "Failed to get account info from MT5"
                }
            
            return {
                "success": True,
                "data": {
                    "login": info.login,
                    "balance": float(info.balance),
                    "equity": float(info.equity),
                    "margin": float(info.margin),
                    "free_margin": float(info.margin_free),
                    "timestamp": datetime.now().isoformat()
                }
            }
        except Exception as e:
            logger.error(f"❌ [账户信息] 获取失败: {e}")
            return {
                "success": False,
                "error": f"Failed to get account info: {str(e)}"
            }
    
    async def _get_open_positions(self, params: dict) -> Dict[str, Any]:
        """
        👁️ 眼睛功能：获取当前所有持仓（用于 Server 端会话状态同步）
        🔴 P0 修复：解决手动平仓后 Server 不知情的问题
        
        🔴 v8.0【标准化】统一返回格式：{success, data, error}
        """
        import MetaTrader5 as mt5_lib
        
        if not await self._ensure_mt5_ready():
            return {
                "success": False,
                "error": "MT5 initialization failed"
            }
        
        try:
            # 获取指定品种的持仓（如果 params 中有 symbol）
            symbol = params.get("symbol", None)
            
            if symbol:
                positions = mt5_lib.positions_get(symbol=symbol)
            else:
                positions = mt5_lib.positions_get()  # 获取所有持仓
            
            # 转换为可序列化的字典列表
            position_list = []
            if positions:
                for pos in positions:
                    position_list.append({
                        "ticket": int(pos.ticket),
                        "symbol": pos.symbol,
                        "type": "BUY" if pos.type == 0 else "SELL",
                        "volume": float(pos.volume),
                        "price_open": float(pos.price_open),
                        "price_current": float(pos.price_current),
                        "profit": float(pos.profit),
                        "swap": float(pos.swap),
                        "commission": float(pos.commission),
                        "sl": float(pos.sl),
                        "tp": float(pos.tp),
                        "time": datetime.fromtimestamp(pos.time).isoformat() if pos.time else None,
                        "comment": pos.comment
                    })
            
            logger.info(f"✅ [持仓上报] 返回 {len(position_list)} 个持仓 | symbol={symbol or 'ALL'}")
            
            return {
                "success": True,
                "data": {
                    "positions": position_list,
                    "count": len(position_list),
                    "account_id": params.get("account_id", ""),
                    "timestamp": datetime.now().isoformat()
                }
            }
        except Exception as e:
            logger.error(f" [持仓上报] 失败: {e}")
            return {
                "success": False,
                "error": f"Failed to get positions: {str(e)}"
            }
    
    async def _get_ohlc_data(self, params: dict) -> Dict[str, Any]:
        """
        👁️ 眼睛功能：获取原始 K 线数据（OHLC）- 极简代理模式
        Desktop 只负责从 MT5 取原始数据，不做任何计算
        Server 端负责特征蒸馏（转为文字描述）
        
        🔴 v8.0【修复】标准化返回格式，确保与 Server 端期望一致
        """
        import MetaTrader5 as mt5_lib
        
        symbol = self._resolve_mt5_symbol(params.get("symbol", "XAUUSD.c"))
        timeframe_str = params.get("timeframe", "H1")
        count = min(params.get("count", 100), 1000)  # 限制最大 1000 根
        
        tf = _get_tf_map().get(timeframe_str, mt5_lib.TIMEFRAME_H1)
        
        if not await self._ensure_mt5_ready():
            return {"success": False, "error": "MT5 initialization failed"}
        
        try:
            # 🏥 方案B：异步执行 MT5 调用，避免阻塞事件循环
            rates = await async_copy_rates_from_pos(symbol, tf, 0, count)
            
            if rates is None or len(rates) == 0:
                return {
                    "success": False,
                    "error": f"No data available for {symbol} on {timeframe_str}",
                }
            
            # 转换为可序列化的字典列表（纯原始数据，无预处理）
            candles = []
            for r in rates:
                candles.append({
                    "time": int(r[0]),  # 🔴 使用 Unix timestamp（整数），便于 Server 端解析
                    "open": float(r[1]),
                    "high": float(r[2]),
                    "low": float(r[3]),
                    "close": float(r[4]),
                    "volume": int(r[5])  # 🔴 统一字段名为 volume（而非 tick_volume）
                })
            
            # 🔴 v8.0【修复】返回标准格式：{success, data}
            return {
                "success": True,
                "data": {
                    "symbol": symbol,
                    "timeframe": timeframe_str,
                    "count": len(candles),
                    "candles": candles
                }
            }
        except Exception as e:
            logger.error(f"❌ [OHLC数据] 获取失败: {e}")
            return {"success": False, "error": str(e)}
    
    async def _get_market_data(self, params: dict) -> Dict[str, Any]:
        """
        👁️ 眼睛功能：获取市场数据（Tick + K线）
        🔴 v8.0【标准化】统一返回格式
        """
        import MetaTrader5 as mt5_lib
        
        symbol = self._resolve_mt5_symbol(params.get("symbol", "XAUUSD.c"))
        timeframe_str = params.get("timeframe", "H1")
        count = params.get("count", 50)
        data_type = params.get("data_type", "tick")
        
        if not await self._ensure_mt5_ready():
            return {"success": False, "error": "MT5 initialization failed"}
        
        try:
            # 获取 Tick 数据
            tick = mt5_lib.symbol_info_tick(symbol)
            tick_dict = {
                "bid": float(tick.bid),
                "ask": float(tick.ask),
                "last": float(tick.last),
                "volume": int(tick.volume) if tick.volume is not None else 0,
                "time": int(tick.time) if tick.time is not None else 0,
                "time_msc": int(tick.time_msc) if hasattr(tick, 'time_msc') and tick.time_msc is not None else 0
            } if tick else {}
            
            # 获取 K 线数据
            tf = _get_tf_map().get(timeframe_str, mt5_lib.TIMEFRAME_H1)
            
            # 🏥 方案B：异步执行 MT5 调用
            rates = await async_copy_rates_from_pos(symbol, tf, 0, count)
            
            rates_list = []
            if rates is not None and len(rates) > 0:
                rates_list = [
                    {"time": datetime.fromtimestamp(r[0]).isoformat(), "open": r[1], "high": r[2],
                     "low": r[3], "close": r[4], "volume": r[5]}
                    for r in rates
                ]

            if not tick_dict and not rates_list:
                return {
                    "success": False,
                    "error": f"No market data for {symbol}",
                }
            
            return {
                "success": True,
                "data": {
                    "tick": tick_dict,
                    "candles": rates_list,
                    "timestamp": datetime.now().isoformat()
                }
            }
        
        except Exception as e:
            logger.error(f"❌ [市场数据] 获取失败: {e}")
            return {
                "success": False,
                "error": f"Failed to get market data: {str(e)}"
            }
    
    async def _get_trade_history(self, params: dict) -> Dict[str, Any]:
        """
        👁️ 眼睛功能：获取历史成交单（用于 RAG 喂养与策略复盘）
        
        🔴 v8.0【标准化】统一返回格式：{success, data, error}
        """
        import MetaTrader5 as mt5_lib
        
        if not await self._ensure_mt5_ready():
            return {
                "success": False,
                "error": "MT5 initialization failed"
            }
            
        try:
            days = params.get("days", 7)
            from_date = datetime.now() - timedelta(days=days)
            history = mt5_lib.history_deals_get(from_date, datetime.now())
            
            if history:
                # 过滤出已平仓的订单，并转换为标准字典
                deals = []
                for h in history:
                    if h.entry == 1: # 1 = DEAL_ENTRY_OUT (平仓)
                        deals.append({
                            "ticket": h.ticket,
                            "time": datetime.fromtimestamp(h.time).isoformat(),
                            "type": "BUY" if h.type == 0 else "SELL",
                            "symbol": h.symbol,
                            "volume": h.volume,
                            "price_open": getattr(h, "price_open", 0.0),
                            "price_close": getattr(h, "price_close", 0.0),
                            "profit": h.profit,
                            "swap": h.swap,
                            "commission": h.commission,
                            "comment": h.comment
                        })
                
                return {
                    "success": True,
                    "data": {
                        "count": len(deals),
                        "deals": deals,
                        "period_days": days
                    }
                }
            else:
                return {
                    "success": True,
                    "data": {
                        "count": 0,
                        "deals": [],
                        "period_days": days
                    }
                }
        except Exception as e:
            logger.error(f"❌ [交易历史] 获取失败: {e}")
            return {
                "success": False,
                "error": f"Failed to get trade history: {str(e)}"
            }
    
    async def _get_tick_data(self, params: dict) -> Dict[str, Any]:
        """
        ️ 眼睛功能：获取Tick流数据（用于订单流分析）
        
        Args:
            params: {
                "symbol": "XAUUSD.c",
                "lookback_minutes": 5
            }
        
        🔴 v8.0【标准化】统一返回格式：{success, data, error}
        """
        import MetaTrader5 as mt5_lib
        
        symbol = params.get("symbol", "XAUUSD.c")
        lookback_minutes = params.get("lookback_minutes", 5)
        
        if not await self._ensure_mt5_ready():
            return {
                "success": False,
                "error": "MT5 initialization failed"
            }
        
        try:
            # 🔴 v8.5【修复】获取Tick数据 - 使用合理的时间窗口
            from_time = datetime.now() - timedelta(minutes=lookback_minutes)
            
            # 🔴 [关键修复] 不要硬编码 count=10000，让 MT5 返回实际可用的 Tick 数量
            ticks = mt5_lib.copy_ticks_from(symbol, from_time, 0, mt5_lib.COPY_TICKS_ALL)
            
            logger.info(f" [Tick数据] MT5返回 | ticks类型={type(ticks)} | ticks数量={len(ticks) if ticks is not None else 'None'}")
            
            if ticks is None or len(ticks) == 0:
                logger.warning(f"️ [Tick数据] 无可用数据 | symbol={symbol}")
                return {
                    "success": False,
                    "error": f"No tick data available for {symbol}"
                }
            
            import pandas as pd
            df = pd.DataFrame(ticks)
            
            # 转换为列表格式
            tick_list = []
            for _, row in df.iterrows():
                tick_list.append({
                    "time": int(row['time']),
                    "bid": float(row['bid']),
                    "ask": float(row['ask']),
                    "last": float(row['last']),
                    "volume": int(row['volume']),
                    "flags": int(row['flags'])
                })
            
            logger.info(f"📊 [Tick数据] 成功获取 {len(tick_list)} 条 Tick | {symbol}")
            
            return {
                "success": True,
                "data": {
                    "symbol": symbol,
                    "count": len(tick_list),
                    "ticks": tick_list,
                    "lookback_minutes": lookback_minutes
                }
            }
        except Exception as e:
            logger.error(f" [Tick数据] 获取失败: {e}")
            return {
                "success": False,
                "error": f"Failed to get tick data: {str(e)}"
            }
    
    async def _get_economic_calendar(self, params: dict) -> Dict[str, Any]:
        """
        ️ 眼睛功能：获取经济日历（宏观背景感知）
        
        🔴 v8.0【标准化】统一返回格式：{success, data, error}
        """
        try:
            # Observer 端简化版：返回空数据，由 Server 端处理
            return {
                "success": True,
                "data": {
                    "source": "observer",
                    "date": datetime.now().strftime("%Y-%m-%d"),
                    "events": [],
                    "timestamp": datetime.now().isoformat(),
                    "message": "经济日历功能建议在 Server 端实现"
                }
            }
        except Exception as e:
            logger.error(f"❌ [经济日历] 获取失败: {e}")
            return {
                "success": False,
                "error": f"Failed to fetch economic calendar: {str(e)}"
            }
    
    async def _get_news_rss(self, params: dict) -> Dict[str, Any]:
        """
        🆕 v8.3【新闻情感】获取 RSS 新闻（用于 Server 端 FinBERT 分析）
        """
        try:
            # Observer 端简化版：返回空数据
            return {
                "success": True,
                "data": {
                    "source": "observer",
                    "news": [],
                    "timestamp": datetime.now().isoformat(),
                    "message": "新闻 RSS 功能建议在 Server 端实现"
                }
            }
        except Exception as e:
            logger.error(f"❌ [新闻RSS] 获取失败: {e}")
            return {
                "success": False,
                "error": f"Failed to get news RSS: {str(e)}"
            }
    
    async def _get_market_depth(self, params: dict) -> Dict[str, Any]:
        """
        🆕 v8.5【订单流】获取市场深度（DOM）数据
        """
        import MetaTrader5 as mt5_lib
        
        symbol = params.get("symbol", "XAUUSD.c")
        
        if not await self._ensure_mt5_ready():
            return {
                "success": False,
                "error": "MT5 initialization failed"
            }
        
        try:
            book = mt5_lib.market_book_get(symbol)
            
            if not book:
                return {
                    "success": True,
                    "data": {
                        "symbol": symbol,
                        "depth": [],
                        "message": "No market depth data available"
                    }
                }
            
            # 转换为标准格式
            depth_list = []
            for item in book:
                depth_list.append({
                    "price": float(item.price),
                    "volume": float(item.volume),
                    "type": str(item.type)  # MARKET_BOOK_TYPE_SELL / BUY
                })
            
            logger.info(f"📊 [DOM数据] 成功获取 {len(depth_list)} 条挂单 | {symbol}")
            
            return {
                "success": True,
                "data": {
                    "symbol": symbol,
                    "depth": depth_list,
                    "count": len(depth_list),
                    "timestamp": datetime.now().isoformat()
                }
            }
        except Exception as e:
            logger.error(f"❌ [DOM数据] 获取失败: {e}")
            return {
                "success": False,
                "error": f"Failed to get market depth: {str(e)}"
            }
    
    async def _search_market_intelligence(self, params: dict) -> Dict[str, Any]:
        """
        🧠 特征蒸馏工具：获取指定品种的多时间尺度市场情报
        
        Observer 端简化版：返回基础数据，由 Server 端进行特征蒸馏
        """
        try:
            symbol = params.get("symbol", "XAUUSD.c")
            timeframes = params.get("timeframes", ["M15", "H1"])
            
            # 获取最新价格
            import MetaTrader5 as mt5_lib
            tick = mt5_lib.symbol_info_tick(symbol)
            
            return {
                "success": True,
                "data": {
                    "symbol": symbol,
                    "current_price": float(tick.bid) if tick else 0,
                    "timeframes": timeframes,
                    "timestamp": datetime.now().isoformat(),
                    "message": "市场情报特征蒸馏由 Server 端实现"
                }
            }
        except Exception as e:
            logger.error(f"❌ [市场情报] 获取失败: {e}")
            return {
                "success": False,
                "error": f"Failed to get market intelligence: {str(e)}"
            }
    
    async def _check_impact_events(self, params: dict) -> Dict[str, Any]:
        """
        ⚠️ 风险预警工具：查询即将发生的重大经济事件
        
        Observer 端简化版：返回空数据
        """
        try:
            return {
                "success": True,
                "data": {
                    "events": [],
                    "timestamp": datetime.now().isoformat(),
                    "message": "经济事件查询由 Server 端实现"
                }
            }
        except Exception as e:
            logger.error(f"❌ [风险事件] 查询失败: {e}")
            return {
                "success": False,
                "error": f"Failed to check impact events: {str(e)}"
            }
    
    async def _execute_trade_intent(self, params: dict) -> Dict[str, Any]:
        """
        🤖 执行交易意图（Observer 端不实现，由 Desktop 端处理）
        """
        return {
            "success": False,
            "error": "交易执行功能仅在 Desktop 端实现"
        }
