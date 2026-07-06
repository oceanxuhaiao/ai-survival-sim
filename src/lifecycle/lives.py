"""跨生命持久化数据层

每条 Life 是一次完整游戏生命的数据。LivesStore 处理读/写/聚合,
把 Life 列表落到 JSON 文件 (saves/lives.json)。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional


@dataclass
class Life:
    """一条完整生命的数据(死亡时定格或玩家读档重置时落档)"""
    life_id: int                       # 递增; 玩家可见
    death_cause: str                   # "thirst" | "hunger" | "energy" | "abandoned"
    duration_ticks: int                # 这次活了多久 (1 tick = 1 游戏分钟)
    decision_count: int
    last_10_decisions: list = field(default_factory=list)
    seen_resources: dict = field(default_factory=dict)   # {"water": [(15,15)], ...}
    final_stats: dict = field(default_factory=dict)       # {hunger, thirst, energy}
    wall_clock_start: str = ""         # ISO 格式现实开始时间(可选)
    wall_clock_end: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Life":
        return cls(
            life_id=d["life_id"],
            death_cause=d["death_cause"],
            duration_ticks=d["duration_ticks"],
            decision_count=d["decision_count"],
            last_10_decisions=list(d.get("last_10_decisions", [])),
            seen_resources=dict(d.get("seen_resources", {})),
            final_stats=dict(d.get("final_stats", {})),
            wall_clock_start=d.get("wall_clock_start", ""),
            wall_clock_end=d.get("wall_clock_end", ""),
        )


class LivesStore:
    """跨生命本地存储 — 写到 saves/lives.json"""

    MAX_LIVES = 100  # 防膨胀上限

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.lives: list[Life] = []
        self.load()

    # ---------- 持久化 ----------

    def load(self) -> None:
        """从磁盘读; 文件不存在或损坏时优雅降级为空"""
        if not self.path.exists():
            self.lives = []
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            self.lives = []
            return
        raw = data.get("lives", []) if isinstance(data, dict) else []
        self.lives = [Life.from_dict(d) for d in raw]

    def save(self) -> None:
        """写到磁盘; 失败不抛(只打印,游戏仍可玩)"""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "version": "1.0",
                "lives": [life.to_dict() for life in self.lives],
            }
            self.path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            import sys
            print(f"[lives] failed to save lives to {self.path}", file=sys.stderr)

    # ---------- 查询 ----------

    def last(self) -> Optional[Life]:
        """最近一条已记录的生命(用于根据上局调整本局)"""
        return self.lives[-1] if self.lives else None

    def recent(self, n: int) -> list:
        """最近 n 条生命(用于统计和"前世遗言"展示)"""
        return self.lives[-n:] if self.lives else []

    def cause_counts(self) -> dict:
        """统计各死因出现次数, 如 {"thirst": 3, "hunger": 1}"""
        out: dict = {}
        for life in self.lives:
            cause = life.death_cause or "unknown"
            out[cause] = out.get(cause, 0) + 1
        return out

    def all_seen_resources(self) -> dict:
        """聚合所有生命里见过的资源(类型 -> set of pos tuples)"""
        out: dict = {}
        for life in self.lives:
            for rtype, positions in (life.seen_resources or {}).items():
                bucket = out.setdefault(rtype, set())
                for pos in positions:
                    bucket.add(tuple(pos)) if not isinstance(pos, tuple) else bucket.add(pos)
        # set → list (JSON 友好)
        return {k: sorted(v) for k, v in out.items()}

    def counts_by_cause(self, cause: str) -> int:
        """特定死因累计次数(用于阶梯式强化调整)"""
        return sum(1 for life in self.lives if life.death_cause == cause)

    # ---------- 修改 ----------

    def record(self, life: Life) -> None:
        """追加一条 Life, 修剪到 MAX_LIVES, 立即落盘"""
        self.lives.append(life)
        if len(self.lives) > self.MAX_LIVES:
            # 保留最新的 MAX_LIVES 条
            self.lives = self.lives[-self.MAX_LIVES:]
        self.save()

    def clear(self) -> None:
        """清空所有记录(用于重置进度)"""
        self.lives = []
        self.save()


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
