from dataclasses import dataclass, field
from typing import List


@dataclass
class ItemConfig:
    id: str
    name: str
    template: str
    tracked: bool = True


@dataclass
class Settings:
    monitor_index: int = 1
    telegram_enabled: bool = True
    check_interval_seconds: float = 2.0
    heartbeat_seconds: int = 60
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    items: List[ItemConfig] = field(default_factory=list)
