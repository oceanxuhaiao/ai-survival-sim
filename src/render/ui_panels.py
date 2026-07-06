"""UI 面板：状态 + 决策日志 + 实验员控件"""

import pygame

from src.render import theme


class DecisionPanel:
    """决策日志：历史 10 条 + 当前决策高亮"""

    HISTORY_VISIBLE = 10

    def __init__(self, surface, x, y, width, height):
        self.surface = surface
        self.rect = pygame.Rect(x, y, width, height)
        self.font = theme.get_font(14)
        self.small = theme.get_font(12)
        self.last_history = []  # 来自 world.history

    def draw(self, world, current_decision):
        pygame.draw.rect(self.surface, theme.COL_PANEL_BG, self.rect)
        y = self.rect.y + 8
        title = self.font.render("决策日志 (最近10条)", True, theme.COL_TEXT)
        self.surface.blit(title, (self.rect.x + 8, y))
        y += 22
        # 历史（最近 N 条，最新的在最上）
        for entry in world.history[-self.HISTORY_VISIBLE:][::-1]:
            line = self._format_entry(entry)
            txt = self.small.render(line, True, theme.COL_TEXT_DIM)
            self.surface.blit(txt, (self.rect.x + 8, y))
            y += 16
        # 当前决策高亮
        if current_decision:
            y += 8
            title2 = self.font.render("当前决策", True, theme.COL_TEXT)
            self.surface.blit(title2, (self.rect.x + 8, y))
            y += 20
            perception = current_decision.get("perception", "")
            thought = current_decision.get("thought", "")
            action = current_decision.get("action")
            parse_status = current_decision.get("parse_status", "ok")
            for line in [
                f"感知: {perception}",
                f"思考: {thought}",
                f"动作: {action.action_name() if action else 'none'}"
                f"({action.params() if action else {}})",
                f"解析: {self._status_icon(parse_status)} {parse_status}",
            ]:
                txt = self.small.render(line, True, theme.COL_TEXT)
                self.surface.blit(txt, (self.rect.x + 8, y))
                y += 16

    def _format_entry(self, e):
        # entry 可能是 dict（来自 _record_decision）或 DecisionEntry
        tick = e.get("tick", 0)
        action_name = e.get("action_name", e.get("action", "?"))
        status = e.get("status", e.get("parse_status", "ok"))
        icon = self._status_icon(status)
        return f"t={tick} {icon} {action_name}"

    @staticmethod
    def _status_icon(status):
        if status in ("ok", "executed"):
            return "[ok]"
        if status in ("fallback", "blocked", "warn"):
            return "[W]"
        return "[X]"


class StatusPanel:
    """状态面板：tick/时间/数值条/位置/背包/视野统计/记忆/决策次数/运行时长"""

    def __init__(self, surface, x, y, width, height):
        self.surface = surface
        self.rect = pygame.Rect(x, y, width, height)
        self.font = theme.get_font(14)
        self.small = theme.get_font(12)

    def draw(self, world):
        pygame.draw.rect(self.surface, theme.COL_PANEL_BG, self.rect)
        x = self.rect.x + 8
        y = self.rect.y + 8
        # 标题
        title = self.font.render("小蓝 状态", True, theme.COL_TEXT)
        self.surface.blit(title, (x, y))
        y += 22
        # tick + 时间
        p = world.player
        t = world.time
        lines = [
            f"tick {world.tick_count}  第{t.day}天 {t.hour:02d}:00",
            f"phase: {t.phase}",
        ]
        for ln in lines:
            self.surface.blit(self.small.render(ln, True, theme.COL_TEXT_DIM), (x, y))
            y += 16
        y += 4
        # 数值条
        for label, val in [("hunger", p.hunger), ("thirst", p.thirst), ("energy", p.energy)]:
            self._draw_bar(x, y, label, val)
            y += 22
        y += 4
        # 位置/背包/视野/记忆/决策/运行时长
        visible = sum(
            1
            for e in world.entities
            if abs(e.pos[0] - p.pos[0]) + abs(e.pos[1] - p.pos[1]) <= 6
        )
        runtime = (
            f"{int(world.real_elapsed_seconds // 60)}m"
            f"{int(world.real_elapsed_seconds % 60):02d}s"
        )
        for ln in [
            f"位置 ({p.pos[0]},{p.pos[1]})  "
            f"背包: {'空' if not p.inventory else len(p.inventory)}",
            f"视野内 {visible} 物体",
            f"记忆 {len(p.memory)} 位置",
            f"决策 #{world.decision_count}  运行时 {runtime}",
        ]:
            self.surface.blit(self.small.render(ln, True, theme.COL_TEXT_DIM), (x, y))
            y += 16

    def _draw_bar(self, x, y, label, value):
        bar_w = self.rect.width - 16 - 70
        text = self.small.render(f"{label} {int(value):3d}", True, theme.COL_TEXT)
        self.surface.blit(text, (x, y))
        # bar
        bx = x + 70
        pygame.draw.rect(self.surface, (60, 60, 70), (bx, y + 2, bar_w, 10))
        fill = int(bar_w * max(0, min(100, value)) / 100)
        if value > 60:
            col = theme.COL_BAR_GOOD
        elif value > 30:
            col = theme.COL_BAR_MID
        else:
            col = theme.COL_BAR_BAD
        pygame.draw.rect(self.surface, col, (bx, y + 2, fill, 10))


class ExperimenterPanel:
    """实验员控制：暂停/单步/时间倍率/移动实体/注入指令/保存/加载"""

    def __init__(self, surface, x, y, width, height):
        self.surface = surface
        self.rect = pygame.Rect(x, y, width, height)
        self.font = theme.get_font(14)
        self.small = theme.get_font(12)
        self.buttons = []  # list of (rect, label, callback_name)
        self._build_buttons()
        # 信息行(选中实体 / 注入指令)的起始 y: 在最底按钮下方 6px
        # (旧的 self.rect.height - 60 硬编码在 height=200 的面板里会和 N/E/S/W 行重叠)
        self.info_y = (
            max(r.y + r.height for r, _, _ in self.buttons) + 6
            if self.buttons
            else self.rect.y + 24
        )

    def _build_buttons(self):
        bx = self.rect.x + 8
        by = self.rect.y + 24
        bw, bh = 70, 22
        gap = 6
        # 第 1 组 4 按钮：2x2 网格
        for i, (label, name) in enumerate([
            ("暂停/继续", "toggle_pause"),
            ("单步", "step"),
            ("保存", "save"),
            ("加载", "load"),
        ]):
            r = pygame.Rect(
                bx + (i % 2) * (bw + gap),
                by + (i // 2) * (bh + gap),
                bw, bh,
            )
            self.buttons.append((r, label, name))
        # 时间倍率按钮
        tm_y = by + 2 * (bh + gap) + 10
        for i, m in enumerate([1, 2, 5]):
            r = pygame.Rect(bx + i * (40 + gap), tm_y, 40, bh)
            self.buttons.append((r, f"{m}x", f"time_mult_{m}"))
        # 移动实体按钮
        mv_y = tm_y + bh + gap + 14
        for i, d in enumerate(["N", "E", "S", "W"]):
            r = pygame.Rect(bx + i * (40 + gap), mv_y, 40, bh)
            self.buttons.append((r, d, f"move_{d}"))

    def handle_click(self, mouse_pos):
        for rect, label, name in self.buttons:
            if rect.collidepoint(mouse_pos):
                return name
        return None

    def draw(self, game_state):
        pygame.draw.rect(self.surface, theme.COL_PANEL_BG, self.rect)
        x = self.rect.x + 8
        y = self.rect.y + 6
        title = self.font.render("实验员控制", True, theme.COL_TEXT)
        self.surface.blit(title, (x, y))
        for rect, label, name in self.buttons:
            col = (60, 60, 70)
            if name.startswith("time_mult_"):
                m = int(name.split("_")[-1])
                if game_state.time_multiplier == m:
                    col = theme.COL_BAR_GOOD
            if name == "toggle_pause" and game_state.paused:
                col = theme.COL_BAR_BAD
            pygame.draw.rect(self.surface, col, rect)
            txt = self.small.render(label, True, theme.COL_TEXT)
            self.surface.blit(txt, (rect.x + 6, rect.y + 4))
        # 选中实体 / 注入指令提示(放在所有按钮下方,避免重叠)
        sel_y = self.info_y
        info = f"选中实体: {game_state.selected_entity_id or '(无)'}"
        self.surface.blit(
            self.small.render(info, True, theme.COL_TEXT_DIM), (x, sel_y)
        )
        inj = game_state.injected_instruction or "(无)"
        self.surface.blit(
            self.small.render(f"注入指令: {inj}", True, theme.COL_TEXT_DIM),
            (x, sel_y + 18),
        )
