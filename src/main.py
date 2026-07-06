"""游戏主类 + 主循环（M2b + M3 + M4：UI 面板 + 实验员控制 + 存档 + Game Over + CLI）"""

import argparse
import os
import sys

import pygame

from src.config import (
    WINDOW_WIDTH, WINDOW_HEIGHT,
    AI_DECISION_INTERVAL_SEC, PANEL_WIDTH,
    SAVE_DIR,
)
from src.world.world import World
from src.world.tiles import TileType
from src.render.scene import SceneRenderer
from src.render import theme
from src.render.ui_panels import DecisionPanel, StatusPanel, ExperimenterPanel
from src.ai.controller import FakeAIController


def parse_args(argv=None):
    """解析 CLI 参数（不解析 sys.argv，测试可显式传入）"""
    p = argparse.ArgumentParser(prog="ai-survival-sim")
    p.add_argument("--hunger", type=float, default=None,
                   help="玩家初始 hunger")
    p.add_argument("--thirst", type=float, default=None,
                   help="玩家初始 thirst")
    p.add_argument("--energy", type=float, default=None,
                   help="玩家初始 energy")
    p.add_argument("--pos", type=int, nargs=2, default=None, metavar=("X", "Y"),
                   help="玩家初始位置 (x y)")
    p.add_argument("--real-ai", action="store_true",
                   help="使用 ollama 真实 AI（不可用时降级为假 AI）")
    return p.parse_args(argv)


class Game:
    def __init__(self, args=None):
        if args is None:
            # 允许无参构造（向后兼容旧测试/调用）
            args = argparse.Namespace(
                hunger=None, thirst=None, energy=None,
                pos=None, real_ai=False,
            )
        pygame.init()
        pygame.display.set_caption("AI 生存模拟实验")
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        self.clock = pygame.time.Clock()

        # 世界
        self.world = World()
        # 应用 CLI 覆盖
        if getattr(args, "hunger", None) is not None:
            self.world.player.hunger = args.hunger
        if getattr(args, "thirst", None) is not None:
            self.world.player.thirst = args.thirst
        if getattr(args, "energy", None) is not None:
            self.world.player.energy = args.energy
        if getattr(args, "pos", None) is not None:
            x, y = args.pos
            if 0 <= x < self.world.width and 0 <= y < self.world.height:
                self.world.player.pos = (x, y)

        # 场景子表面（左侧）
        scene_w = WINDOW_WIDTH - PANEL_WIDTH
        scene_rect = pygame.Rect(0, 0, scene_w, WINDOW_HEIGHT)
        self.scene_surface = self.screen.subsurface(scene_rect)
        self.scene = SceneRenderer(self.scene_surface)

        # 右侧三面板
        panel_x = WINDOW_WIDTH - PANEL_WIDTH
        self.status_panel = StatusPanel(self.screen, panel_x, 0, PANEL_WIDTH, 200)
        self.decision_panel = DecisionPanel(self.screen, panel_x, 200, PANEL_WIDTH, 320)
        self.experimenter_panel = ExperimenterPanel(
            self.screen, panel_x, 520, PANEL_WIDTH, 200
        )
        self.panel_rect = pygame.Rect(
            panel_x, 0, PANEL_WIDTH, WINDOW_HEIGHT
        )

        # AI（--real-ai 不可用时友好降级为假 AI）
        self.use_real_ai = bool(getattr(args, "real_ai", False))
        self.ai = self._init_ai()
        self.last_ai_call_ms = 0
        self.current_decision = None

        # 实验员状态
        self.paused = False
        self.time_multiplier = 1
        self.selected_entity_id = None
        self._entity_ids = [e.entity_id for e in self.world.entities]
        self.injected_instruction = None
        self.input_mode = False
        self.input_buffer = ""

        # Game Over 状态（M4 Task 29）
        self.game_over = False
        self.game_over_cause = ""

        # 启用文本输入（pygame.TEXTINPUT 需要此调用才能收到 Unicode 输入）
        try:
            pygame.key.start_text_input()
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    # AI 初始化（含 --real-ai 友好降级）
    # ------------------------------------------------------------------ #

    def _init_ai(self):
        """根据 self.use_real_ai 选择真/假 AI；真 AI 不可用时降级 + 警告"""
        if not self.use_real_ai:
            return FakeAIController()
        # 真 AI：先 health_check，连不上则降级
        from src.ollama_client import OllamaClient
        from src.ai.controller import OllamaAIController
        client = OllamaClient()
        if not client.health_check():
            # 兼容 Windows GBK 控制台：忽略非 ASCII 字符的错误
            try:
                print("[WARN] ollama unavailable, falling back to fake AI")
            except UnicodeEncodeError:
                pass
            return FakeAIController()
        return OllamaAIController(client, injected=self.injected_instruction)

    def run(self):
        running = True
        try:
            while running:
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        self._handle_click(event.pos)
                    elif event.type == pygame.TEXTINPUT and self.input_mode:
                        self.input_buffer += event.text
                    elif event.type == pygame.KEYDOWN:
                        self._handle_key(event)

                # Game Over 状态机：检测 + 锁定 AI tick
                self._update_game_over()

                if not self.paused and not self.game_over:
                    for _ in range(self.time_multiplier):
                        self._ai_tick()
                        self.world.tick()
                        self.world.real_elapsed_seconds += 1 / 60

                self._render()
                pygame.display.flip()
                self.clock.tick(60)
        finally:
            try:
                pygame.key.stop_text_input()
            except Exception:
                pass
            pygame.quit()
            sys.exit(0)

    # ------------------------------------------------------------------ #
    # Game Over 状态机（M4 Task 29）
    # ------------------------------------------------------------------ #

    def _update_game_over(self) -> None:
        """每帧检查 world.is_game_over()；触发后锁定 cause。"""
        if self.game_over:
            return
        if not self.world.is_game_over():
            return
        self.game_over = True
        p = self.world.player
        if p.hunger <= 0:
            self.game_over_cause = "\u9965\u997f"
        elif p.thirst <= 0:
            self.game_over_cause = "\u8131\u6c34"
        elif p.energy <= 0:
            self.game_over_cause = "\u529b\u7aed"
        else:
            self.game_over_cause = "\u672a\u77e5"

    # ------------------------------------------------------------------ #
    # 输入
    # ------------------------------------------------------------------ #

    def _handle_click(self, pos):
        name = self.experimenter_panel.handle_click(pos)
        if name is None:
            return
        # Game over 状态下：只允许 load，其他点击一律忽略
        if self.game_over:
            if name == "load":
                self._load_game()
                # 加载成功会重置 self.world；通过 _update_game_over 自动清状态
            return
        if name == "toggle_pause":
            self.paused = not self.paused
        elif name == "step":
            if self.paused:
                self._ai_tick()
                self.world.tick()
        elif name.startswith("time_mult_"):
            self.time_multiplier = int(name.split("_")[-1])
            self.paused = False
        elif name in ("move_N", "move_E", "move_S", "move_W"):
            self._move_selected_entity(name)
        elif name == "save":
            self._save_game()
        elif name == "load":
            self._load_game()

    def _handle_key(self, event):
        if self.input_mode:
            if event.key == pygame.K_RETURN:
                self.injected_instruction = self.input_buffer
                self.input_buffer = ""
                self.input_mode = False
            elif event.key == pygame.K_BACKSPACE:
                self.input_buffer = self.input_buffer[:-1]
            elif event.key == pygame.K_ESCAPE:
                self.input_mode = False
                self.input_buffer = ""
            return
        # Game over 状态：键盘也禁用
        if self.game_over:
            return
        if event.key == pygame.K_TAB:
            if self._entity_ids:
                cur = self.selected_entity_id
                idx = (
                    self._entity_ids.index(cur) + 1
                    if cur in self._entity_ids
                    else 0
                )
                self.selected_entity_id = self._entity_ids[
                    idx % len(self._entity_ids)
                ]
        elif event.key in (pygame.K_n, pygame.K_e, pygame.K_s, pygame.K_w):
            if self.selected_entity_id:
                d = {
                    pygame.K_n: (0, -1),
                    pygame.K_e: (1, 0),
                    pygame.K_s: (0, 1),
                    pygame.K_w: (-1, 0),
                }[event.key]
                self._move_selected_entity_delta(d)
        elif event.key == pygame.K_i:
            self.input_mode = True
            self.input_buffer = ""

    def _move_selected_entity(self, name):
        delta_map = {
            "move_N": (0, -1),
            "move_E": (1, 0),
            "move_S": (0, 1),
            "move_W": (-1, 0),
        }
        self._move_selected_entity_delta(delta_map[name])

    def _move_selected_entity_delta(self, delta):
        for e in self.world.entities:
            if e.entity_id == self.selected_entity_id:
                nx, ny = e.pos[0] + delta[0], e.pos[1] + delta[1]
                if 0 <= nx < self.world.width and 0 <= ny < self.world.height:
                    tile = self.world.get_tile(nx, ny)
                    if tile and tile.value in ("grass", "cave"):
                        e.pos = (nx, ny)
                break

    # ------------------------------------------------------------------ #
    # 存档（M3 Task 28）
    # ------------------------------------------------------------------ #

    def _save_path(self) -> str:
        return os.path.join(SAVE_DIR, "latest.json")

    def _save_game(self):
        from src.persistence import save_world
        os.makedirs(SAVE_DIR, exist_ok=True)
        path = self._save_path()
        save_world(self.world, path)
        print(f"[experimenter] saved to {path}")

    def _load_game(self):
        from src.persistence import load_world
        path = self._save_path()
        if not os.path.exists(path):
            print(f"[experimenter] no save at {path} (skip)")
            return
        try:
            self.world = load_world(path)
        except (FileNotFoundError, ValueError) as e:
            print(f"[experimenter] load failed: {e} (skip)")
            return
        # 取消 in-flight AI 状态：简化实现，强制重置
        if hasattr(self.ai, "_in_flight"):
            self.ai._in_flight = False
        if hasattr(self.ai, "_result"):
            self.ai._result = None
        # 重置 AI 调度节流，避免加载后立刻又 dispatch 一次旧世界快照
        self.last_ai_call_ms = pygame.time.get_ticks()
        self.current_decision = None
        # 重新拉取实体 id 列表（加载后实体可能被替换）
        self._entity_ids = [e.entity_id for e in self.world.entities]
        # 加载后检查是否需要重置 game over 状态
        if self.game_over and not self.world.is_game_over():
            self.game_over = False
            self.game_over_cause = ""
        print(f"[experimenter] loaded from {path}")

    # ------------------------------------------------------------------ #
    # AI + tick
    # ------------------------------------------------------------------ #

    def _ai_tick(self):
        # 把实验员注入指令同步到 AI（FakeAI 也用 injected 占位）
        if hasattr(self.ai, "injected"):
            self.ai.injected = self.injected_instruction
        now = pygame.time.get_ticks()
        if now - self.last_ai_call_ms >= AI_DECISION_INTERVAL_SEC * 1000:
            snap = self.world.snapshot_for_ai()
            self.ai.dispatch(snap)
            self.last_ai_call_ms = now
        result = self.ai.poll_result()
        if result is None:
            return
        # FakeAIController 直接返回 action；OllamaAIController 返回 dict
        if isinstance(result, dict):
            action = result.get("action")
            self.current_decision = result
        else:
            action = result
            self.current_decision = None
        if action is not None:
            self.world.apply_ai_action(action, tick=self.world.tick_count)

    # ------------------------------------------------------------------ #
    # 渲染
    # ------------------------------------------------------------------ #

    def _render(self):
        # 整屏填背景
        self.screen.fill(theme.COL_BG)
        # 左侧场景
        self.scene.draw(self.world)
        # 右侧面板区域（先填底色）
        pygame.draw.rect(self.screen, theme.COL_BG, self.panel_rect)

        # 三面板
        self.status_panel.draw(self.world)
        self.decision_panel.draw(self.world, self.current_decision)

        # 给 ExperimenterPanel 用的轻量 game_state 视图
        game_state = _GameStateView(
            paused=self.paused,
            time_multiplier=self.time_multiplier,
            selected_entity_id=self.selected_entity_id,
            injected_instruction=self.injected_instruction,
        )
        self.experimenter_panel.draw(game_state)

        # 输入模式提示
        if self.input_mode:
            self._draw_input_overlay()

        # Game Over 红色遮罩 + 死因文字（M4 Task 29）
        if self.game_over:
            self._draw_game_over()

    def _draw_input_overlay(self):
        overlay_h = 32
        overlay = pygame.Surface(
            (self.screen.get_width(), overlay_h), pygame.SRCALPHA
        )
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))
        font = theme.get_font(14)
        prompt = f"[\u8f93\u5165\u6307\u4ee4] {self.input_buffer}_   (Enter \u6ce8\u5165 / Esc \u53d6\u6d88)"
        txt = font.render(prompt, True, theme.COL_TEXT)
        self.screen.blit(txt, (10, 8))

    def _draw_game_over(self):
        """红色半透明遮罩 + 居中死因文字"""
        w, h = self.screen.get_width(), self.screen.get_height()
        overlay = pygame.Surface((w, h), pygame.SRCALPHA)
        overlay.fill((180, 30, 30, 140))
        self.screen.blit(overlay, (0, 0))
        font = theme.get_font(28)
        msg = f"\u5c0f\u84dd\u6b7b\u4e8e{self.game_over_cause}"
        txt = font.render(msg, True, theme.COL_TEXT)
        self.screen.blit(
            txt,
            (w // 2 - txt.get_width() // 2, h // 2 - txt.get_height() // 2),
        )
        # 副标题
        small = theme.get_font(14)
        sub = small.render(
            "\u70b9\u51fb \u52a0\u8f7d \u6309\u94ae\u4ee5\u52a0\u8f7d\u5b58\u6863\u6062\u590d",
            True, theme.COL_TEXT,
        )
        self.screen.blit(
            sub,
            (w // 2 - sub.get_width() // 2, h // 2 + txt.get_height() // 2 + 10),
        )


class _GameStateView:
    """ExperimenterPanel.draw 需要的轻量 game_state 视图"""

    def __init__(self, paused, time_multiplier, selected_entity_id, injected_instruction):
        self.paused = paused
        self.time_multiplier = time_multiplier
        self.selected_entity_id = selected_entity_id
        self.injected_instruction = injected_instruction


def main():
    args = parse_args()
    Game(args).run()


if __name__ == "__main__":
    main()
