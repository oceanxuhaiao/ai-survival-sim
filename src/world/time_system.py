from dataclasses import dataclass

def phase_for_hour(hour: int) -> str:
    if 5 <= hour < 7:
        return "dawn"
    if 7 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 19:
        return "evening"
    return "night"

@dataclass
class GameTime:
    total_minutes: int = 0

    @property
    def hour(self) -> int:
        return (self.total_minutes // 60) % 24

    @property
    def day(self) -> int:
        return self.total_minutes // (24 * 60) + 1

    @property
    def phase(self) -> str:
        return phase_for_hour(self.hour)

    def advance(self, minutes: int) -> None:
        self.total_minutes += minutes

    def to_dict(self) -> dict:
        return {
            "total_minutes": self.total_minutes,
            "day": self.day,
            "hour": self.hour,
            "phase": self.phase,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "GameTime":
        """从 dict 恢复：只持久化 total_minutes（day/hour/phase 派生）"""
        return cls(total_minutes=d["total_minutes"])

    def restore_from_dict(self, d: dict) -> "GameTime":
        """就地恢复：保持现有 GameTime 实例（避免破坏 world 的引用）"""
        self.total_minutes = d["total_minutes"]
        return self
