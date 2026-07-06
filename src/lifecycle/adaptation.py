"""跨生命策略调整器 (Rule A)

设计目的: 让小蓝从历史死亡中学到"哪个资源我经常缺"
- Rule A (本文件): 死因 → 阈值偏移 — 渴死过 → 更早开始找水
- Rule B (集成在 snapshot_for_ai): LivesStore.all_seen_resources() 直接喂给 AI,
  让它"记得"上次/上上次见过的水/食/休息点位置

注意: thresholds 是相对偏移, 不是绝对值. 调整器接受当前 base 阈值,
返回新 dict (不修改入参) — 让 caller (主循环, 单元测试) 决定要不要应用.
"""

from __future__ import annotations

from typing import Dict

from src.lifecycle.lives import LivesStore


class StrategyAdjuster:
    """根据历史死因生成阈值偏移 / 人类可读的"前世遗言"摘要"""

    # 单次死因偏移量: 1 次死亡 +5 阈值
    THIRST_DEATH_BUMP = 5
    HUNGER_DEATH_BUMP = 5
    ENERGY_DEATH_BUMP = 5

    # 总上限: 同一资源阈值最多比 base 高 MAX_BUMP, 防止一味躲懒
    MAX_BUMP = 20

    # 死因 → 阈值 key 映射
    CAUSE_TO_KEY = {
        "thirst": "thirst",
        "hunger": "hunger",
        "energy": "energy",
    }

    CAUSE_TO_BUMP = {
        "thirst": THIRST_DEATH_BUMP,
        "hunger": HUNGER_DEATH_BUMP,
        "energy": ENERGY_DEATH_BUMP,
    }

    def __init__(self, store: LivesStore):
        self.store = store

    # ---------- Rule A: 阈值调整 ----------

    def adjusted_thresholds(self, base: Dict[str, int | float]) -> Dict[str, int | float]:
        """根据死因计数, 返回各资源 key 的新阈值.

        Args:
            base: 例如 {"thirst": 75, "hunger": 60, "energy": 50}

        Returns:
            新 dict (不修改 base). 任何 base 里没有的 key 都会保留.

        规则:
            cause_counts = {"thirst": 3, ...}
            offset["thirst"] = min(3 * 5, MAX_BUMP=20) = 15
            thresholds["thirst"] = base["thirst"] + 15
        """
        counts = self.store.cause_counts()
        out: Dict[str, int | float] = dict(base)
        for cause, key in self.CAUSE_TO_KEY.items():
            bump_step = self.CAUSE_TO_BUMP[cause]
            offset = min(counts.get(cause, 0) * bump_step, self.MAX_BUMP)
            if key in out:
                out[key] = out[key] + offset
        return out

    # ---------- Rule B 接口: 已知资源位置 (聚合直接来自 LivesStore) ----------

    def known_resource_positions(self) -> dict:
        """聚合所有生命里见过的资源位置 -> {type: sorted list of positions}.

        完全透传到 LivesStore.all_seen_resources(); 在这里包一层是因为
        caller (snapshot 注入) 不应该直接依赖 LivesStore.
        """
        return self.store.all_seen_resources()

    # ---------- 人类可读摘要 (前世遗言 / 死亡屏幕) ----------

    def suggestion_summary(self) -> str:
        """生成一段中文"前世遗言"风格的策略建议 — 用于死亡画面展示."""
        lives = self.store.recent(self._SUMMARY_WINDOW)
        if not lives:
            return "小蓝首次冒险 — 没有前世的记忆, 凭直觉走吧。"

        # 死因分布 (最近 N 条)
        recent_causes: Dict[str, int] = {}
        for life in lives:
            cause = life.death_cause or "unknown"
            recent_causes[cause] = recent_causes.get(cause, 0) + 1

        # 找最高频死因
        top_cause, top_count = max(recent_causes.items(), key=lambda kv: kv[1])

        # 中性汇总: 次数 + 死亡总时长
        total_ticks = sum(l.duration_ticks for l in lives)
        causes_zh = {
            "thirst": "渴死",
            "hunger": "饿死",
            "energy": "累死",
            "abandoned": "被放弃",
        }
        primary_zh = causes_zh.get(top_cause, top_cause)

        parts = [
            f"前世小蓝死了 {len(lives)} 次,",
            f"最多因「{primary_zh}」 ({top_count}/{len(lives)})。",
            f"最长活过 {max(l.duration_ticks for l in lives)} 分钟,",
            f"平均 {total_ticks // len(lives)} 分钟。",
        ]

        # 推荐语: 根据 top cause 给出策略
        recommendation = self._recommend_for(top_cause)
        if recommendation:
            parts.append(recommendation)
        return "".join(parts)

    _SUMMARY_WINDOW = 10  # 最近多少条 Life 进入摘要

    def _recommend_for(self, cause: str) -> str:
        recs = {
            "thirst": "本局会更早开始寻路找水, 看见水就走过去。",
            "hunger": "本局看见食物树/灌木会优先过去吃, 别再错过。",
            "energy": "本局会在体力走低时主动找休息点睡眠。",
        }
        return recs.get(cause, "")
