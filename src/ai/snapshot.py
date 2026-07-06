"""WorldSnapshot：只读的 AI 视图"""

from dataclasses import dataclass


@dataclass
class WorldSnapshot:
    player: object
    entities: list
    memory: list
    time: dict
    vision_radius: int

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
        }
