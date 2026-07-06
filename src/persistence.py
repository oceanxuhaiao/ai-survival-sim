"""存档与加载（M3 Task 27）"""

import json
import os

from src.config import SAVE_VERSION


def save_world(world, path: str) -> None:
    """将 world 序列化为 JSON 写入 path。

    文件格式:
        {
            "version": "0.1.0",
            ...world.to_dict()...
        }
    """
    data = world.to_dict()
    data["version"] = SAVE_VERSION
    # ensure_ascii=False 支持中文 name，indent=2 便于人工检查
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_world(path: str):
    """从 path 加载并返回一个新的 World 实例。

    Raises:
        FileNotFoundError: path 不存在
        ValueError: 存档 version 与当前 SAVE_VERSION 不一致
        json.JSONDecodeError: 文件不是合法 JSON
    """
    from src.world.world import World  # 延迟导入避免循环

    if not os.path.exists(path):
        raise FileNotFoundError(path)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if data.get("version") != SAVE_VERSION:
        raise ValueError(
            f"save version {data.get('version')!r} != {SAVE_VERSION!r}"
        )
    w = World()
    w.from_dict(data)
    return w
