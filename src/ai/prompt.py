"""prompt 组装"""

SYSTEM_PROMPT = """你是生存游戏中的一个像素小人"小蓝"。你的目标是活下去。

【核心数值】
- hunger: 0-100, 100=饱, 0=饿死
- thirst: 0-100, 100=不渴, 0=渴死
- energy: 0-100, 100=精力充沛, 0=累死

【世界规则】
- 40x30 网格,你只能在格子间移动
- 视野半径6格,只能看到这范围内的物体(用相对坐标)
- 每2秒你会重新决策一次,两次决策之间你会持续执行上一个动作

【可用动作】必须严格输出JSON:
{"perception":"<1句:你看到什么>",
 "thought":"<2-3句:推理,包括对状态的判断>",
 "action":"<动作名>",
 "params":{...}}

动作清单:
  move(dir)         dir ∈ {north,south,east,west}
  pickup(item_id)   拾取脚下或视野内的可拾取物
  consume(type)     type ∈ {food,water},吃一个食物/喝一次水
  sleep()           在脚下必须是 rest_spot,恢复 energy
  wait()            原地等待1 tick
  remember_location(name,type) 把当前位置和 type 记入长期记忆
  explore_mode()    进入主动探索模式:优先往未探索方向走

【示例】
输入: hunger=30, 视野内有 food_tree@N2
输出: {"perception":"北边2格有果树,3个果实",
       "thought":"饥饿值30偏低,需要立即进食,走过去摘果子",
       "action":"move","params":{"dir":"north"}}
"""


def _relative_dir(src, dst) -> str:
    """生成相对方向字符串,如 N2 / SE3 / same"""
    dx = dst[0] - src[0]
    dy = dst[1] - src[1]
    s = ""
    if dy < 0:
        s += "N"
    if dy > 0:
        s += "S"
    if dx < 0:
        s += "W"
    if dx > 0:
        s += "E"
    if not s:
        s = "same"
    dist = abs(dx) + abs(dy)
    return f"{s}{dist}"


def build_user_prompt(snap, injected=None) -> str:
    """把 WorldSnapshot 转成 user prompt 文本"""
    p = snap.player
    lines = []
    if injected:
        lines.append(f"【实验员指令】{injected}")
        lines.append("")
    lines.append("=== 状态 ===")
    t = snap.time
    lines.append(
        f"tick {t.get('total_minutes', 0)} | "
        f"第{t['day']}天 {t['hour']:02d}:00 | phase: {t['phase']}"
    )
    lines.append(f"hunger:{p.hunger:.0f} thirst:{p.thirst:.0f} energy:{p.energy:.0f}")
    cur = ""
    if p.current_action:
        cur = (
            f"{p.current_action.action_name()}"
            f"({p.current_action.params()}) "
            f"还剩{p.action_ticks_left} tick"
        )
    lines.append(f"位置: ({p.pos[0]},{p.pos[1]}) | 当前动作: {cur or '无'}")
    lines.append("")
    lines.append(f"=== 视野内 (半径{snap.vision_radius}) ===")
    if not snap.entities:
        lines.append("(空)")
    for e in snap.entities:
        rel = _relative_dir(p.pos, e.pos)
        extra = ""
        if hasattr(e, "food_amount") and e.food_amount is not None:
            extra = f" 剩{e.food_amount}果"
        elif hasattr(e, "comfort") and e.comfort is not None:
            extra = f" comfort={e.comfort}"
        lines.append(f"- {e.type}@{rel}{extra}")
    lines.append("")
    lines.append(f"=== 长期记忆 ({len(snap.memory)}条) ===")
    for m in snap.memory[:5]:
        lines.append(
            f"- \"{m['name']}\": {m['type']}@({m['pos'][0]},{m['pos'][1]}) "
            f"最后见 tick {m['last_seen_tick']}"
        )
    if not snap.memory:
        lines.append("(无)")
    lines.append("")
    lines.append("=== 决策 (输出JSON) ===")
    return "\n".join(lines)
