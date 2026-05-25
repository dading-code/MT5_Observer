"""
MT5 Observer WebSocket 客户端 — 仅 MCP 拉取模式

QuantDinger 通过 WebSocket 发送 mcp_request，Observer 响应 mcp_response。
不推送 public_market_data / tick_data，与远程 Server HTTP API 无关。
"""
import asyncio
import json
import logging
import os
import sys
import time

import MetaTrader5 as mt5_lib
import websockets

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.mt5_connector import MT5Connector

logger = logging.getLogger(__name__)


class DataPusher:
    """保留类名以兼容 main_window / start_no_gui。"""

    def __init__(self, config: dict, log_callback=None):
        self.config = config
        self.log_callback = log_callback
        self.connector = MT5Connector()
        self.is_running = False
        self.ws_uri = config.get(
            "ws_uri",
            "ws://127.0.0.1:8765/ws/v1/agent/test_account?token=test-token",
        )
        self.symbols = config.get("symbols") or config.get("selected_symbols") or []
        self.mcp_request_timestamps: list[float] = []
        self.max_mcp_per_10s = int(config.get("max_mcp_per_10s", 20))

    def log(self, msg: str) -> None:
        if self.log_callback:
            self.log_callback(msg)
        logger.info(msg)

    async def start(self):
        """连接 QuantDinger WebSocket，仅处理 MCP 请求 + 心跳。"""
        self.is_running = True
        self.log("[STARTUP] MT5 Observer MCP 模式启动（无推送）")

        mt5_path = self.config.get("mt5_path", "")
        if not mt5_path or not os.path.exists(mt5_path):
            self.log(f"[ERROR] MT5 路径无效: {mt5_path}")
            return

        loop = asyncio.get_running_loop()
        init_ok = await loop.run_in_executor(None, self.connector.initialize, mt5_path)
        if not init_ok:
            self.log("[ERROR] MT5 初始化失败，请确认终端已登录且路径正确")
            return

        if self.config.get("enable_dom_subscribe", False):
            await self._subscribe_dom_once()

        reconnect_attempts = 0
        max_reconnect_delay = 60

        while self.is_running:
            try:
                if reconnect_attempts > 0:
                    delay = min(2 ** reconnect_attempts, max_reconnect_delay)
                    self.log(f"[RETRY] {delay}s 后重连 (第 {reconnect_attempts} 次)...")
                    await asyncio.sleep(delay)

                self.log(f"[CONNECT] 连接 QuantDinger: {self.ws_uri}")
                async with websockets.connect(
                    self.ws_uri,
                    ping_interval=30,
                    ping_timeout=60,
                    open_timeout=60,
                ) as websocket:
                    reconnect_attempts = 0
                    self.log("[OK] WebSocket 已连接（MCP 拉取模式）")
                    await self._run_session(websocket)

            except websockets.exceptions.ConnectionClosed as e:
                reconnect_attempts += 1
                self.log(f"[WARN] WebSocket 断开: {e}")
            except ConnectionRefusedError:
                reconnect_attempts += 1
                self.log("[FAIL] 连接被拒绝，请确认 QuantDinger 后端 WebSocket(8765) 已启动")
            except Exception as e:
                reconnect_attempts += 1
                self.log(f"[FAIL] 连接异常: {e}")

        self.connector.shutdown()
        self.log("[STOP] Observer 已停止")

    async def _subscribe_dom_once(self) -> None:
        """可选：预订阅 DOM，供 get_market_depth MCP 工具使用。"""
        self.log("[INFO] 预订阅 DOM（可选）...")
        for symbol in self.symbols:
            if mt5_lib.market_book_add(symbol):
                self.log(f"[OK] [DOM] {symbol} 订阅成功")
            else:
                code = mt5_lib.last_error()
                self.log(f"[WARN] [DOM] {symbol} 订阅失败 | err={code}")

    async def _run_session(self, websocket) -> None:
        mcp_task = asyncio.create_task(self._mcp_handler_loop(websocket))
        heartbeat_task = asyncio.create_task(self._heartbeat_loop(websocket))
        try:
            done, pending = await asyncio.wait(
                {mcp_task, heartbeat_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                exc = task.exception()
                if exc and not isinstance(exc, asyncio.CancelledError):
                    self.log(f"[WARN] 会话任务异常: {exc}")
        finally:
            self.log("[INFO] WebSocket 会话结束")

    async def _heartbeat_loop(self, websocket) -> None:
        while self.is_running:
            await asyncio.sleep(25)
            try:
                await websocket.send(json.dumps({"type": "heartbeat"}))
            except websockets.exceptions.ConnectionClosed:
                break
            except Exception as e:
                self.log(f"[WARN] 心跳发送失败: {e}")
                break

    async def _mcp_handler_loop(self, websocket) -> None:
        from collector.mcp_handler import ObserverMCPHandler

        mcp_handler = ObserverMCPHandler(self.connector, self.symbols)
        self.log("[OK] [MCP] 处理器就绪，等待 QuantDinger 拉取请求...")
        pending_tasks: set[asyncio.Task] = set()

        try:
            while self.is_running:
                message = await websocket.recv()
                try:
                    msg = json.loads(message)
                except json.JSONDecodeError:
                    self.log("[WARN] 收到非 JSON 消息，已忽略")
                    continue

                msg_type = msg.get("type")

                if msg_type == "mcp_request":
                    task = asyncio.create_task(
                        self._handle_mcp_request(websocket, mcp_handler, msg)
                    )
                    pending_tasks.add(task)
                    task.add_done_callback(pending_tasks.discard)
                elif msg_type in ("ping", "heartbeat", "pong", "connection_established", "stats", "backlog_replay"):
                    continue
                else:
                    self.log(f"[DEBUG] 忽略消息类型: {msg_type}")
        except websockets.exceptions.ConnectionClosed:
            self.log("[WARN] WebSocket 关闭，MCP 监听退出")
        finally:
            if pending_tasks:
                await asyncio.gather(*pending_tasks, return_exceptions=True)

    async def _handle_mcp_request(self, websocket, mcp_handler, msg: dict) -> None:
        request_id = msg.get("request_id")
        tool_name = msg.get("tool_name")
        params = msg.get("params") or {}

        now = time.time()
        self.mcp_request_timestamps = [ts for ts in self.mcp_request_timestamps if now - ts < 10]
        if len(self.mcp_request_timestamps) >= self.max_mcp_per_10s:
            self.log(f"⚠️ [MCP限流] 拒绝: {tool_name}")
            await websocket.send(json.dumps({
                "type": "mcp_response",
                "request_id": request_id,
                "tool_name": tool_name,
                "success": False,
                "error": f"Rate limit exceeded: max {self.max_mcp_per_10s} requests per 10 seconds",
            }))
            return

        self.mcp_request_timestamps.append(now)
        self.log(f"📥 [MCP] 收到请求: {tool_name} (ID: {request_id})")

        try:
            result = await mcp_handler.handle_mcp_request(tool_name, params)
            await websocket.send(json.dumps({
                "type": "mcp_response",
                "request_id": request_id,
                "tool_name": tool_name,
                **result,
            }))
            ok = result.get("success") if "success" in result else not result.get("error")
            err = result.get("error", "")
            if ok:
                self.log(f"✅ [MCP] {tool_name} 响应已发送 (ID: {request_id})")
            else:
                self.log(f"❌ [MCP] {tool_name} 失败: {err or 'unknown'} (ID: {request_id})")
        except websockets.exceptions.ConnectionClosed:
            self.log(f"[WARN] [MCP] 连接已断，无法响应 {tool_name}")
        except Exception as e:
            self.log(f"❌ [MCP] {tool_name} 处理失败: {e}")
            try:
                await websocket.send(json.dumps({
                    "type": "mcp_response",
                    "request_id": request_id,
                    "tool_name": tool_name,
                    "success": False,
                    "error": str(e),
                }))
            except Exception:
                pass

    def stop(self) -> None:
        self.is_running = False
        self.log("[STOP] 停止请求已发送")
