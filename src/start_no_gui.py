"""
MT5 Observer 简化版启动脚本 - 无 GUI
仅启动 MCP 服务（拉取模式）
QuantDinger 按需拉取品种数据，无需预先配置品种列表
"""
import sys
import os
import asyncio
import json

# 添加 src 目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 60)
print("MT5 Observer (MCP 拉取模式)")
print("=" * 60)

async def start_observer():
    try:
        from collector.data_pusher import DataPusher
        
        # 加载配置
        config_path = os.path.join(os.path.dirname(__file__), 'config.json')
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        # 拉取模式：不需要预先配置品种列表
        mt5_path = config.get('mt5_path')
        ws_uri = config.get('ws_uri', 'ws://localhost:8765/ws/v1/agent/test_account?token=test-token')
        
        print(f"配置加载成功")
        print(f"  MT5路径: {mt5_path}")
        print(f"  WS地址: {ws_uri}")
        print(f"  模式: MCP 拉取模式（QuantDinger按需获取品种）")
        
        # 创建配置（品种列表可为空，由QuantDinger按需请求）
        pusher_config = {
            "mt5_path": mt5_path,
            "ws_uri": ws_uri,
            "symbols": []  # 空列表，拉取模式不需要预先配置
        }
        
        # 创建并启动数据推送器（仅MCP服务）
        pusher = DataPusher(pusher_config)
        await pusher.start()
        
    except KeyboardInterrupt:
        print("\n收到中断信号，退出...")
    except Exception as e:
        print(f"启动失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(start_observer())
