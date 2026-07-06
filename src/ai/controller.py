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
    """简单规则：饿就找最近食物，渴就找最近水，困就找最近休息点"""

    def __init__(self):
        self.last_result = None
        self.last_snapshot = None
        self.injected = None  # 占位：与 OllamaAIController 接口一致

    def dispatch(self, snapshot):
        self.last_snapshot = snapshot
        self.last_result = self._decide(snapshot)

    def poll_result(self):
        r = self.last_result
        self.last_result = None
        return r

    def _decide(self, snap):
        p = snap.player
        if p.hunger < 40:
            for e in snap.entities:
                if e.type in ("food_tree", "bush") and getattr(e, "food_amount", 0) > 0:
                    return self._move_toward(p.pos, e.pos)
        if p.thirst < 40:
            for e in snap.entities:
                if e.type == "water":
                    return self._move_toward(p.pos, e.pos)
        if p.energy < 30:
            for e in snap.entities:
                if e.type == "rest_spot":
                    return self._move_toward(p.pos, e.pos)
        return ExploreModeAction()

    @staticmethod
    def _move_toward(src, dst):
        sx, sy = src
        dx, dy = dst
        if dx > sx:
            return MoveAction(dir="east")
        if dx < sx:
            return MoveAction(dir="west")
        if dy > sy:
            return MoveAction(dir="south")
        if dy < sy:
            return MoveAction(dir="north")
        return WaitAction()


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

    def __init__(self, client, injected=None):
        self.client = client
        self.injected = injected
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
            {"role": "user", "content": build_user_prompt(snapshot, self.injected)},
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
