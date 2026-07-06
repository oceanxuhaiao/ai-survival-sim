"""WorldSnapshot：只读的 AI 视图"""

from dataclasses import dataclass, field


@dataclass
class WorldSnapshot:
    player: object
    entities: list
    memory: list
    time: dict
    vision_radius: int
    # M5 lifecycle (Rule B): 跨生命已知资源位置 — {type: [(x,y), ...]}
    # 由 StrategyAdjuster.known_resource_positions() 喂入; 缺省时为空
    known_resources: dict = field(default_factory=dict)
    # AI 寻路需要:玩家 4 邻居 walkability, 避免撞墙死锁
    # {dir_name: bool}. 例: {"north": True, "south": False, "east": True, "west": True}
    walkable_dirs: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "player": {
                "pos": self.player.pos,
                "hunger": self.player.hunger,
                "thirst": self.player.thirst,
                "energy": self.player.energy,
            },
            "entities": [
                {
                    "id": e.entity_id,
                    "type": e.type,
                    "pos": e.pos,
                    "food_amount": getattr(e, "food_amount", None),
                    "comfort": getattr(e, "comfort", None),
                }
                for e in self.entities
            ],
            "memory": self.memory,
            "time": self.time,
            "vision_radius": self.vision_radius,
            "known_resources": self.known_resources,
        }
