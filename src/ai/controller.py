"""AIController 接口 + 假 AI + Ollama 接入实现"""

import threading

from src.world.entities import (
    MoveAction, PickupAction, ConsumeAction, SleepAction,
    WaitAction, RememberLocationAction, ExploreModeAction,
)
from src.ai.parser import parse_response
from src.ai.prompt import SYSTEM_PROMPT, build_user_prompt


class AIController:
    """AI 控制器基类"""
    def dispatch(self, snapshot):
        ...
    def poll_result(self):
        ...


class FakeAIController(AIController):
    """简单规则: 缺资源就寻找 - Consume 优先(避免卡水边), 找不到再走过去"""

    # AI 行动阈值(只在低于阈值时采取行动)
    # 开局面板 70/70/100 —— 为了避免一开局 thirst=70 < 80 立即疯狂找水,
    # 把 thirst 阈值设为稍低于初始值的 75,这样开局 thirst 不触发,直到下降到 75 才动手。
    # 食物与体力阈值高一些,只有真缺才动,不分散精力
    THIRST_THRESHOLD = 75
    HUNGER_THRESHOLD = 60
    ENERGY_THRESHOLD = 50

    def __init__(self, thresholds: dict | None = None):
        """Args:
            thresholds: 可选 dict 覆盖类常量, e.g. {"thirst": 80, "hunger": 65}.
                        StrategyAdjuster.adjusted_thresholds() 出来的结果直接 feed 这里.
                        缺省时使用类常量 THIRST/HUNGER/ENERGY_THRESHOLD.
        """
        self.thresholds: dict = {
            "thirst": FakeAIController.THIRST_THRESHOLD,
            "hunger": FakeAIController.HUNGER_THRESHOLD,
            "energy": FakeAIController.ENERGY_THRESHOLD,
        }
        if thresholds:
            self.thresholds.update(thresholds)
        self.last_result = None
        self.last_snapshot = None
        self.injected = None  # 占位：与 OllamaAIController 接口一致
        # 防振荡: 上次决策的方向若实际执行, 这次避免走相反方向
        self._last_decision_dir: str | None = None
        self._last_decision_executed: bool | None = None

    # 方便只读访问当前阈值(测试 / 调试用)
    @property
    def thirst_threshold(self) -> float:
        return self.thresholds["thirst"]

    @property
    def hunger_threshold(self) -> float:
        return self.thresholds["hunger"]

    @property
    def energy_threshold(self) -> float:
        return self.thresholds["energy"]

    def dispatch(self, snapshot):
        self.last_snapshot = snapshot
        self.last_result = self._decide(snapshot)
        # 记录本次决策方向(给下一次 _decide 算 avoid)
        a = self.last_result
        if isinstance(a, MoveAction):
            self._last_decision_dir = a.dir
            self._last_decision_executed = None  # 等 world.apply_ai_action 写回
        else:
            self._last_decision_dir = None
            self._last_decision_executed = None

    def poll_result(self):
        r = self.last_result
        self.last_result = None
        return r

    def mark_last_executed(self, ok: bool) -> None:
        """world.apply_ai_action() 之后回调: 记录 last_decision 是否真正执行.
        用于 anti-backtrack: 只有真执行的 move 才能反向回避(否则上次撞墙
        还强制反向就完全动不了).
        """
        self._last_decision_executed = ok

    def _decide(self, snap):
        p = snap.player
        # 读实例阈值(per-life, 由 StrategyAdjuster 喂入)
        t_thirst = self.thresholds["thirst"]
        t_hunger = self.thresholds["hunger"]
        t_energy = self.thresholds["energy"]
        walkable = getattr(snap, "walkable_dirs", None) or {}
        # 防振荡(12,14)↔(13,14): 上次决策方向成功执行 → 这次跳过其反向
        avoid_dir = None
        opposite_dir = {"north": "south", "south": "north",
                        "east": "west", "west": "east"}
        if (self._last_decision_dir is not None
                and self._last_decision_executed is True):
            avoid_dir = opposite_dir.get(self._last_decision_dir)
        # === 浮动优先级 ===
        # 哪个值/阈值比最低, 谁最紧急, 先处理.
        # 同时也意味着: 阈值相同/差距不大时, 衰减快的资源会先归零.
        needs = []
        if p.thirst < t_thirst:
            needs.append(("water", p.thirst / max(t_thirst, 1)))
        if p.hunger < t_hunger:
            needs.append(("food", p.hunger / max(t_hunger, 1)))
        if p.energy < t_energy:
            needs.append(("rest", p.energy / max(t_energy, 1)))
        needs.sort(key=lambda x: x[1])  # ratio 升序 → 最紧急在前
        # === 1) 相邻紧急资源立即消费 ===
        for kind, _ in needs:
            if kind == "water":
                for e in snap.entities:
                    if e.type == "water" and self._is_adj(p.pos, e.pos):
                        return ConsumeAction(type="water")
            elif kind == "food":
                for e in snap.entities:
                    if e.type in ("food_tree", "bush") \
                            and getattr(e, "food_amount", 0) > 0 \
                            and self._is_adj(p.pos, e.pos):
                        return ConsumeAction(type="food")
            elif kind == "rest":
                for e in snap.entities:
                    if e.type == "rest_spot" and tuple(p.pos) == tuple(e.pos):
                        return SleepAction()
        # === 2) 按 urgency 顺序寻路 ===
        for kind, _ in needs:
            if kind == "water":
                mv = self._move_toward_target(p, snap, "water", avoid=avoid_dir)
                if mv is not None:
                    return mv
            elif kind == "food":
                mv = self._move_toward_target(
                    p, snap, ("food_tree", "bush"),
                    predicate=lambda e: getattr(e, "food_amount", 0) > 0,
                    avoid=avoid_dir,
                )
                if mv is not None:
                    return mv
            elif kind == "rest":
                mv = self._move_toward_target(p, snap, "rest_spot", avoid=avoid_dir)
                if mv is not None:
                    return mv
        # 所有需求满足(无 urgency)时, 也别原地踏步:
        # 1) 优先朝 known **food / rest_spot** 走 (跨生命 wisdom)
        #    注意: water 不在 fallback 里 — water entity 总在水 tile 上,
        #    朝 water 走会撞到 water tile 然后振荡 (15,14) ↔ (16,14).
        #    water 只在 urgency 触发时才追 (上面的 needs 循环)
        # 2) 再退到任意 walkable 方向 (west > east > north > south)
        walkable = getattr(snap, "walkable_dirs", None) or {}
        for target_kind in ("rest_spot", "food"):
            if target_kind == "food":
                mv = self._move_toward_target(
                    p, snap, ("food_tree", "bush"),
                    predicate=lambda e: getattr(e, "food_amount", 0) > 0,
                    avoid=avoid_dir,
                )
            else:
                mv = self._move_toward_target(p, snap, "rest_spot", avoid=avoid_dir)
            if isinstance(mv, MoveAction):
                return mv
        # default west/east/north/south fallback, also avoid backtrack
        for d in ("west", "east", "north", "south"):
            if d == avoid_dir:
                continue
            if walkable.get(d, True):
                return MoveAction(dir=d)
        return ExploreModeAction()

    @staticmethod
    def _move_toward_target(player, snap, type_or_types, predicate=lambda e: True,
                            avoid=None):
        """找一个目标走. 优先选 next-step 可达的最近目标(避免撞墙死锁).

        策略:
          1) 视野内 candidates → 过滤 immediate-reachable 的 → 选 Manhattan 最近
          2) 都不可达则用 known_resources 跨生命地图, 同样过滤 immediate-reachable
          3) 还都不可达则退回到 nearest(保留原行为,不再死锁)

        Args:
            player: 有 .pos
            snap: WorldSnapshot, 含 .entities + known_resources + walkable_dirs
            type_or_types: str 或 tuple[str]
            predicate: 对 visible entity 用的额外 filter (e.g. food_amount > 0)
            avoid: 可选 dir_name. 强制 _move_toward() 跳过该方向(防振荡).

        Returns MoveAction (or WaitAction 当已在终点), 没找到返回 None.
        """
        if isinstance(type_or_types, str):
            type_set = {type_or_types}
        else:
            type_set = set(type_or_types)
        walkable = getattr(snap, "walkable_dirs", None) or {}

        def _dir_toward(p_pos, tgt_pos):
            """返回朝向 tgt 的 immediate 方向, 已在终点返回 None."""
            sx, sy = p_pos
            tx, ty = tgt_pos
            if tx > sx: return "east"
            if tx < sx: return "west"
            if ty > sy: return "south"
            if ty < sy: return "north"
            return None

        def _reachable(tgt_pos):
            d = _dir_toward(player.pos, tgt_pos)
            if d is None:
                return True  # 已在终点
            if d == avoid:
                return False  # 显式禁用此方向
            return walkable.get(d, True)

        # 1) 视野内 immediate-reachable 的最近目标
        visible_all = [e for e in snap.entities
                       if e.type in type_set and predicate(e)]
        visible_ok = [e for e in visible_all if _reachable(e.pos)]
        if visible_ok:
            return FakeAIController._move_toward_nearest_entity(
                player.pos, visible_ok, walkable=walkable, avoid=avoid)
        # 2) known_resources immediate-reachable
        known_raw = getattr(snap, "known_resources", None) or {}
        known_all = []
        for t in type_set:
            for pos in known_raw.get(t, []) or []:
                known_all.append(tuple(pos))
        known_ok = [p_ for p_ in known_all if _reachable(p_)]
        if known_ok:
            return FakeAIController._move_toward_nearest_pos(
                player.pos, known_ok, walkable=walkable, avoid=avoid)
        # 3) 兜底: 仍挑 nearest, _move_toward() 也会感知 walkable + avoid
        if visible_all:
            return FakeAIController._move_toward_nearest_entity(
                player.pos, visible_all, walkable=walkable, avoid=avoid)
        if known_all:
            return FakeAIController._move_toward_nearest_pos(
                player.pos, known_all, walkable=walkable, avoid=avoid)
        return None

    @staticmethod
    def _move_toward_nearest_entity(src, entities, walkable=None, avoid=None):
        """对一组 visible entities 挑 Manhattan 距离最近的, 走过去.
        walkable: 可选 dict[dir_name]->bool, 让 _move_toward 走 fallback 而不死锁.
        avoid: 可选 dir_name. 强制走非该方向(防振荡).
        """
        sx, sy = src
        target = min(entities, key=lambda e: abs(e.pos[0] - sx) + abs(e.pos[1] - sy))
        return FakeAIController._move_toward(src, target.pos, walkable=walkable, avoid=avoid)

    @staticmethod
    def _move_toward_nearest_pos(src, positions, walkable=None, avoid=None):
        """对一组 positions 挑最近的, 走过去.
        walkable: 可选 dict[dir_name]->bool, 让 _move_toward 走 fallback 而不死锁.
        avoid: 可选 dir_name. 强制走非该方向.
        """
        sx, sy = src
        target = min(positions, key=lambda p: abs(p[0] - sx) + abs(p[1] - sy))
        return FakeAIController._move_toward(src, target, walkable=walkable, avoid=avoid)

    @staticmethod
    def _is_adj(a, b):
        return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1

    @staticmethod
    def _move_toward(src, dst, walkable=None, avoid=None):
        """朝 dst 走一步. 当首选方向不可走时回退到垂直方向(避免死锁).

        Args:
            src: (x, y)
            dst: (x, y)
            walkable: 可选 dict[dir_name] -> bool. None 时假定全 walkable(原行为).
            avoid: 可选 dir_name. 若候选包含此 dir 则跳过, 避免走回上一格(anti-backtrack).
        """
        sx, sy = src
        dx, dy = dst
        # 决定 preferred 轴 + 其垂直轴(若 dx/dy 均=0 则 preferred = None)
        preferred_axis = None
        perpendicular_axes = []
        if dx > sx:
            preferred_axis = "east"
            perpendicular_axes = ["south", "north"]
        elif dx < sx:
            preferred_axis = "west"
            perpendicular_axes = ["south", "north"]
        elif dy > sy:
            preferred_axis = "south"
            perpendicular_axes = ["east", "west"]
        elif dy < sy:
            preferred_axis = "north"
            perpendicular_axes = ["east", "west"]
        else:
            return WaitAction()
        # 排序尝试: preferred → 垂直 → 反向 → 兜底
        opposite = {"east": "west", "west": "east",
                    "south": "north", "north": "south"}
        candidates = [preferred_axis] + list(perpendicular_axes)
        back = opposite.get(preferred_axis)
        if back and back not in candidates:
            candidates.append(back)
        for d in ("north", "south", "east", "west"):
            if d not in candidates:
                candidates.append(d)
        # 过滤掉 avoid 方向
        if avoid:
            candidates = [c for c in candidates if c != avoid]
            if not candidates:
                return WaitAction()
        if walkable:
            for d in candidates:
                if walkable.get(d, True):
                    return MoveAction(dir=d)
            return WaitAction()
        return MoveAction(dir=candidates[0])

    @staticmethod
    def _opposite_dir_to(prev_pos, cur_pos):
        """从 prev_pos 走到 cur_pos 的方向的反方向(防振荡)."""
        dx = cur_pos[0] - prev_pos[0]
        dy = cur_pos[1] - prev_pos[1]
        # 只处理单步移动 (|dx|+|dy| = 1)
        if abs(dx) + abs(dy) != 1:
            return None
        if dx == 1: return "west"  # 上次 east 走到, 这次避免走回 west
        if dx == -1: return "east"
        if dy == 1: return "north"
        if dy == -1: return "south"
        return None


# === 真 AI 接入:ollama ===

_ACTION_CLASS = {
    "move":               lambda d: MoveAction(dir=d["params"]["dir"]),
    "pickup":             lambda d: PickupAction(item_id=d["params"]["item_id"]),
    "consume":            lambda d: ConsumeAction(type=d["params"]["type"]),
    "sleep":              lambda d: SleepAction(),
    "wait":               lambda d: WaitAction(),
    "remember_location":  lambda d: RememberLocationAction(
        name=d["params"]["name"], type=d["params"]["type"]
    ),
    "explore_mode":       lambda d: ExploreModeAction(),
}


class OllamaAIController(AIController):
    """通过 ollama HTTP 客户端异步获取决策的 AIController。

    关键不变量:
    - 任何 return 路径(包括异常)都必须把 _in_flight 重置为 False
    - dispatch 看到 _in_flight=True 时直接跳过(避免并发)
    - poll_result 仅在 _in_flight=False 且有结果时返回(消费即清空)
    """

    def __init__(self, client, injected=None, adapted_thresholds=None, known_resources=None):
        self.client = client
        self.injected = injected
        # M5 lifecycle: 由 Game._init_ai 传入, 喂到 user prompt 的"本局策略/已知资源"段
        self.adapted_thresholds = adapted_thresholds
        self.known_resources = known_resources
        self._thread = None
        self._result = None
        self._in_flight = False

    def dispatch(self, snapshot) -> None:
        if self._in_flight:
            return
        self._in_flight = True
        self._thread = threading.Thread(
            target=self._call, args=(snapshot,), daemon=True
        )
        self._thread.start()

    def _call(self, snapshot) -> None:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(
                snapshot, self.injected,
                adapted_thresholds=self.adapted_thresholds,
                known_resources=self.known_resources,
            )},
        ]
        try:
            text = self.client.chat(messages)
            result = parse_response(text)
        except Exception as e:
            self._result = {
                "action": WaitAction(),
                "parse_status": "failed",
                "perception": "",
                "thought": "",
                "error": str(e),
            }
            self._in_flight = False
            return

        factory = _ACTION_CLASS.get(result.dict.get("action"))
        try:
            action = factory(result.dict) if factory else WaitAction()
        except Exception:
            action = WaitAction()

        self._result = {
            "action": action,
            "parse_status": result.status,
            "perception": result.perception,
            "thought": result.thought,
        }
        self._in_flight = False

    def poll_result(self):
        if not self._in_flight and self._result is not None:
            r = self._result
            self._result = None
            return r
        return None
