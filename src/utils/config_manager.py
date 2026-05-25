import json
import os
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)

class ConfigManager:
    """配置管理器 - 自动保存和加载用户配置"""
    
    def __init__(self, config_file: str = "config.json"):
        self.config_file = config_file
        self.config = self._load_config()
    
    def _get_config_path(self) -> str:
        """获取配置文件路径（与 main.py 同级目录）"""
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', self.config_file)
    
    def _load_config(self) -> Dict:
        """加载配置文件"""
        config_path = self._get_config_path()
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                logger.info(f"✅ 已加载配置文件: {config_path}")
                return config
            except Exception as e:
                logger.error(f" 加载配置文件失败: {e}")
        
        # 默认配置
        return {
            "mt5_path": "",
            "ws_uri": "ws://localhost:8000/ws/v1/agent/default_account?token=token_default_account",
            "selected_symbols": [],
            "push_interval": 5
        }
    
    def save_config(self, config: Dict):
        """保存配置到文件"""
        config_path = self._get_config_path()
        try:
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            logger.info(f"✅ 配置已保存: {config_path}")
        except Exception as e:
            logger.error(f"❌ 保存配置文件失败: {e}")
    
    def get(self, key: str, default=None):
        """获取配置项"""
        return self.config.get(key, default)
    
    def set(self, key: str, value):
        """设置配置项并自动保存"""
        self.config[key] = value
        self.save_config(self.config)
