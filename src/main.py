"""游戏主类 + 主循环（M2b + M3 + M4：UI 面板 + 实验员控制 + 存档 + Game Over + CLI + M5：Claude Code 自动化）"""

import argparse
import os
import queue
import sys

# M5: 不要在 import 时改 sys.stdout — mcp SDK 内部已捕获了 sys.stdout 引用,
# 一旦在 Python 层重定向会让 MCP 响应被改道到 stderr。
# 改用 OS fd 级 dup2(在 Game.__init__ 期间临时把 fd 1 指向 fd 2, 屏蔽 pygame banner),
# pygame.init() 完成后立刻恢复。

import pygame

from src.config import (
    WINDOW_WIDTH, WINDOW_HEIGHT,
    AI_DECISION_INTERVAL_SEC, AI_DECISION_INTERVAL_TICKS, PANEL_WIDTH,
    SAVE_DIR,
)
from src.world.world import World
from src.world.tiles import TileType
from src.render.scene import SceneRenderer
from src.render import theme
from src.render.ui_panels import DecisionPanel, StatusPanel, ExperimenterPanel
from src.ai.controller import FakeAIController
from src.lifecycle.lives import LivesStore, Life, now_iso
from src.lifecycle.adaptation import StrategyAdjuster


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
    p.add_argument("--model", type=str, default=None,
                   help="ollama 模型名（默认: OllamaClient 内部默认）")
    # M5: headless + MCP 自动化旗标
    p.add_argument("--headless", action="store_true",
                   help="无窗口模式（CI / 截图用，强制 SDL_VIDEODRIVER=dummy）")
    p.add_argument("--m5", action="store_true",
                   help="M5 自动化模式（启动 MCP server，需配合 --headless）")
    args = p.parse_args(argv)
    # headless 必须在 pygame.display.set_mode() 之前设置
    if getattr(args, "headless", False) or getattr(args, "m5", False):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        # 屏蔽 pygame 启动 banner(污染 stdout 上的 MCP 协议流)
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    return args


class Game:
    def __init__(self, args=None):
        if args is None:
            # 允许无参构造（向后兼容旧测试/调用）
            args = argparse.Namespace(
                hunger=None, thirst=None, energy=None,
                pos=None, real_ai=False, model=None,
                headless=False, m5=False,
            )
        # M5: 在 pygame.init() 之前精确做 OS fd 级 stdout -> stderr 重定向
        # (pygame banner 走 PySys_WriteStdout, 绕 Python sys.stdout, 必须 dup2)
        # 重定向后调 pygame.init() 拿到 banner, 再恢复 stdout 给 MCP 协议用。
        self._m5_enabled = bool(getattr(args, "m5", False))
        self._stdout_saved_fd: int | None = None
        if self._m5_enabled:
            try:
                self._stdout_saved_fd = os.dup(1)
                os.dup2(2, 1)
            except OSError:
                self._stdout_saved_fd = None
        pygame.init()
        pygame.display.set_caption("AI 生存模拟实验")
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        self.clock = pygame.time.Clock()
        # M5: pygame.init() 后恢复 stdout(让 MCP 协议写到真 stdout)
        if self._m5_enabled and self._stdout_saved_fd is not None:
            try:
                os.dup2(self._stdout_saved_fd, 1)
                os.close(self._stdout_saved_fd)
                self._stdout_saved_fd = None
            except OSError:
                pass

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
        self.model_name = getattr(args, "model", None)
        self.injected_instruction = None
        # M5 lifecycle: 跨生命持久化 + 策略调整器 — 每次新 Game 实例按前史调整阈值
        self.lives_store = LivesStore(_lives_path())
        self.adjuster = StrategyAdjuster(self.lives_store)
        self.current_life_id = self._next_life_id()
        self._wall_clock_start = now_iso()
        # 把 adjuster 算出的阈值喂给 FakeAI(OllamaAI 通过 system prompt 接入, 见 _build_system_overlay)
        self.adjusted_thresholds = self.adjuster.adjusted_thresholds({
            "thirst": FakeAIController.THIRST_THRESHOLD,
            "hunger": FakeAIController.HUNGER_THRESHOLD,
            "energy": FakeAIController.ENERGY_THRESHOLD,
        })
        self.known_resources = self.adjuster.known_resource_positions()
        self.ai = self._init_ai()
        self.last_ai_call_ms = 0
        # 同步 AI: 初始化为负值,使第一次 _ai_tick 必然 dispatch
        from src.config import AI_DECISION_INTERVAL_TICKS
        self.last_ai_call_tick = -AI_DECISION_INTERVAL_TICKS
        self.current_decision = None

        # 实验员状态
        self.paused = False
        self.time_multiplier = 1
        self.selected_entity_id = None
        self._entity_ids = [e.entity_id for e in self.world.entities]
        self.input_mode = False
        self.input_buffer = ""

        # Game Over 状态（M4 Task 29 + M5 自动复活）
        self.game_over = False
        self.game_over_cause = ""
        self._revive_at_ms: int | None = None  # 死亡后到点自动重生

        # M5: Claude Code 自动化接入
        # 始终构造 _mcp_queue(轻量);仅在 m5 旗标开启时启动 server
        self._mcp_queue: queue.Queue = queue.Queue()
        self._mcp_server = None
        if self._m5_enabled:
            # M5 模式默认暂停,让 Claude Code 完全控制推进节奏
            self.paused = True

        # 启用文本输入（pygame.TEXTINPUT 需要此调用才能收到 Unicode 输入）
        try:
            pygame.key.start_text_input()
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    # AI 初始化（含 --real-ai 友好降级）
    # ------------------------------------------------------------------ #

    def _init_ai(self):
        """根据 self.use_real_ai 选择真/假 AI；真 AI 不可用时降级 + 警告

        M5 lifecycle: 把 adjusted_thresholds 喂给 FakeAI;
        OllamaAI 通过 system_prompt 注入(在 prompt 模块里 fetch adjuster).
        """
        if not self.use_real_ai:
            return FakeAIController(thresholds=self.adjusted_thresholds)
        # 真 AI：先 health_check，连不上则降级
        from src.ollama_client import OllamaClient
        from src.ai.controller import OllamaAIController
        client_kwargs = {}
        if self.model_name:
            client_kwargs["model"] = self.model_name
        client = OllamaClient(**client_kwargs)
        if not client.health_check():
            # 兼容 Windows GBK 控制台：忽略非 ASCII 字符的错误
            try:
                print("[WARN] ollama unavailable, falling back to fake AI")
            except UnicodeEncodeError:
                pass
            return FakeAIController(thresholds=self.adjusted_thresholds)
        return OllamaAIController(
            client, injected=self.injected_instruction,
            adapted_thresholds=self.adjusted_thresholds,
            known_resources=self.known_resources,
        )

    def run(self):
        running = True
        # M5: 启动 MCP server(daemon 线程, stdio 通信)
        if self._m5_enabled:
            # stdout 已在 __init__ 顶部重定向到 stderr
            from src.automation.mcp_server import McpServerThread
            self._mcp_server = McpServerThread(self)
            self._mcp_server.start()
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

                # M5: 帧首 drain MCP 队列(主循环是唯一能安全改状态的线程)
                self._drain_mcp_queue()

                # Game Over 状态机：检测 + 锁定 AI tick
                self._update_game_over()

                # M5 自动复活: 死亡 REVIVE_DELAY_MS 后自动重启世界
                self._check_auto_revive()

                if not self.paused and not self.game_over:
                    for _ in range(self.time_multiplier):
                        self._ai_tick()
                        self.world.tick()
                        self.world.real_elapsed_seconds += 1 / 60

                self._render()
                pygame.display.flip()
                self.clock.tick(60)
        finally:
            # M5: 停止 MCP server
            if self._mcp_server is not None:
                self._mcp_server.stop()
                self._mcp_server = None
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
        """每帧检查 world.is_game_over()；触发后锁定 cause + 落档 Life + 排程自动重启"""
        if self.game_over:
            return
        if not self.world.is_game_over():
            return
        self.game_over = True
        # M5: 排程自动复活 (REVIVE_DELAY_MS 后 _check_auto_revive 会触发)
        self._revive_at_ms = pygame.time.get_ticks() + _REVIVE_DELAY_MS
        p = self.world.player
        if p.hunger <= 0:
            self.game_over_cause = "\u9965\u997f"
            cause_code = "hunger"
        elif p.thirst <= 0:
            self.game_over_cause = "\u8131\u6c34"
            cause_code = "thirst"
        elif p.energy <= 0:
            self.game_over_cause = "\u529b\u7aed"
            cause_code = "energy"
        else:
            self.game_over_cause = "\u672a\u77e5"
            cause_code = "unknown"

        # M5 lifecycle: 落档本局
        try:
            seen = _gather_seen_resources(self.world)
            last10 = _history_tail(self.world.history, 10)
            life = Life(
                life_id=self.current_life_id,
                death_cause=cause_code,
                duration_ticks=self.world.tick_count,
                decision_count=self.world.decision_count,
                last_10_decisions=last10,
                seen_resources=seen,
                final_stats={
                    "hunger": round(p.hunger, 2),
                    "thirst": round(p.thirst, 2),
                    "energy": round(p.energy, 2),
                },
                wall_clock_start=self._wall_clock_start,
                wall_clock_end=now_iso(),
            )
            self.lives_store.record(life)
        except Exception:
            # 落档失败不应阻塞游戏继续
            import traceback
            traceback.print_exc()

    # ------------------------------------------------------------------ #
    # 输入
    # ------------------------------------------------------------------ #

    def _next_life_id(self) -> int:
        """下一条 Life 的递增 id: 从已有 lives 中最大值 + 1, 否则从 1 开始"""
        existing = [l.life_id for l in self.lives_store.lives]
        return (max(existing) + 1) if existing else 1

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
        # M5 复活: 玩家手动加载时, 取消自动复活排程
        self._revive_at_ms = None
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
        self.last_ai_call_tick = self.world.tick_count  # 同步 AI 也对齐
        self.current_decision = None
        # 重新拉取实体 id 列表（加载后实体可能被替换）
        self._entity_ids = [e.entity_id for e in self.world.entities]
        # 加载后检查是否需要重置 game over 状态
        if self.game_over and not self.world.is_game_over():
            self.game_over = False
            self.game_over_cause = ""
        print(f"[experimenter] loaded from {path}")

    # ------------------------------------------------------------------ #
    # M5 自动复活: 死亡 REVIVE_DELAY_MS 后重生
    # ------------------------------------------------------------------ #

    def _check_auto_revive(self) -> None:
        """主循环每帧调; 检测到 _revive_at_ms 到点则触发 _auto_revive()."""
        if not self.game_over:
            return
        if self._revive_at_ms is None:
            return
        if pygame.time.get_ticks() < self._revive_at_ms:
            return
        self._auto_revive()

    def _auto_revive(self) -> None:
        """死亡后自动重启世界:

        - 替换 self.world 为 fresh World() (玩家 70/70/100, 时间 8:00, 地图重置)
        - 重算 life_id / adjusted_thresholds / known_resources (基于刚记录的 Life)
        - 重建 self.ai (按前史阈值)
        - 重置 game_over / 节流 / UI 状态
        - 清掉 _revive_at_ms
        """
        from src.config import PLAYER_START_X, PLAYER_START_Y

        # 让 lives_store 重新加载一次, 确保读到刚 _record() 的 Life
        self.lives_store.load()
        next_state = _next_life_state(
            self.lives_store,
            prev_life_id=self.current_life_id,
        )
        # 重建世界
        self.world = World()
        # 重置 AI in-flight 状态 (避免上一局的决策残留)
        if hasattr(self.ai, "_in_flight"):
            self.ai._in_flight = False
        if hasattr(self.ai, "_result"):
            self.ai._result = None
        # 应用 player attributes
        self.current_life_id = next_state["life_id"]
        self._wall_clock_start = next_state["wall_clock_start"]
        self.adjusted_thresholds = next_state["adjusted_thresholds"]
        self.known_resources = next_state["known_resources"]
        # 重建 AI
        self.ai = self._init_ai()
        # 重置节流 (允许立即 dispatch, 否则再等 3 ticks 才动)
        self.last_ai_call_ms = pygame.time.get_ticks()
        from src.config import AI_DECISION_INTERVAL_TICKS
        self.last_ai_call_tick = self.world.tick_count - AI_DECISION_INTERVAL_TICKS
        self.current_decision = None
        # 重置 UI 状态
        self._entity_ids = [e.entity_id for e in self.world.entities]
        self.selected_entity_id = None
        self.input_mode = False
        self.input_buffer = ""
        # 清 Game Over
        self.game_over = False
        self.game_over_cause = ""
        self._revive_at_ms = None
        # 让 time_multiplier 回到 1 (避免 *8 还在跑)
        self.time_multiplier = 1
        # 取消注入指令 (避免被上局实验员指令污染)
        self.injected_instruction = None
        try:
            print(f"[lifecycle] auto-revive: life_id={self.current_life_id} "
                  f"thresholds={self.adjusted_thresholds} "
                  f"known_resources_count={sum(len(v) for v in self.known_resources.values())}")
        except UnicodeEncodeError:
            pass

    # ------------------------------------------------------------------ #
    # M5: MCP queue drain(主循环帧首调用)
    # ------------------------------------------------------------------ #

    def _drain_mcp_queue(self) -> None:
        """排空 _mcp_queue(预留 hook, 当前 MCP 走同步 dispatch 不入队)

        历史: M5 早期设计走 queue + Event 异步; 现改为 MCP 线程同步 dispatch,
        这个 hook 暂为空操作。保留入口以便未来加 '长任务' 类 action
        (例如等待 N tick) 时不破坏 main loop 线程模型。
        """
        # 当前实现: 同步 dispatch 不入队, 此方法 no-op
        # 主循环每帧调用, 开销 < 1us
        pass

    # ------------------------------------------------------------------ #
    # AI + tick
    # ------------------------------------------------------------------ #

    def _ai_tick(self):
        # 把实验员注入指令同步到 AI（FakeAI 也用 injected 占位）
        if hasattr(self.ai, "injected"):
            self.ai.injected = self.injected_instruction
        # 同步 AI (FakeAIController, 无 _in_flight 标志) 按 tick 节流——否则被真实秒卡死
        # 异步 AI (OllamaAIController) 按真实秒节流——避免 ollama 爆
        is_async = hasattr(self.ai, "_in_flight")
        now = pygame.time.get_ticks()
        if is_async:
            should_dispatch = (now - self.last_ai_call_ms) >= AI_DECISION_INTERVAL_SEC * 1000
        else:
            should_dispatch = (
                self.world.tick_count - self.last_ai_call_tick
                >= AI_DECISION_INTERVAL_TICKS
            )
        if should_dispatch:
            snap = self.world.snapshot_for_ai(known_resources=self.known_resources)
            self.ai.dispatch(snap)
            self.last_ai_call_ms = now
            self.last_ai_call_tick = self.world.tick_count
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
            status = self.world.apply_ai_action(action, tick=self.world.tick_count)
            # 通知 AI 这次决策是否执行成功(用于 anti-backtrack)
            if hasattr(self.ai, "mark_last_executed"):
                self.ai.mark_last_executed(status == "executed")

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
        """红色半透明遮罩 + 居中死因文字 + 前世遗言 + 最后 5 条决策复盘"""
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
        # M5 lifecycle: 前世遗言面板 (StrategyAdjuster 给出人类可读摘要)
        self._draw_prior_life_panel()
        # 复盘：最后 5 条决策
        self._draw_death_review()

    def _draw_death_review(self):
        """在 Game Over 画面下半部分展示最后 5 条决策的简要复盘"""
        history = self.world.history[-5:] if self.world.history else []
        if not history:
            return
        w, h = self.screen.get_width(), self.screen.get_height()
        small = theme.get_font(13)
        # 复盘框：屏幕底部居中(避开前世遗言面板)
        title_font = theme.get_font(15)
        title = title_font.render(
            f"\u590d\u76d8 \u6700\u540e {len(history)} \u6761\u51b3\u7b56",
            True, theme.COL_TEXT,
        )
        box_w = 700
        box_x = (w - box_w) // 2
        box_y = h // 2 + 80 + 90  # 前世遗言面板 ~80px 留位
        # 背景框
        box = pygame.Surface((box_w, 24 * len(history) + 30), pygame.SRCALPHA)
        box.fill((0, 0, 0, 120))
        self.screen.blit(box, (box_x, box_y))
        # 标题
        self.screen.blit(title, (box_x + 8, box_y + 4))
        # 决策行
        for i, h_entry in enumerate(history):
            line = _format_history_line(h_entry)
            txt = small.render(line, True, theme.COL_TEXT)
            self.screen.blit(txt, (box_x + 8, box_y + 24 + i * 22))

    def _draw_prior_life_panel(self):
        """M5 lifecycle: 死亡时展示"前世遗言" — StrategyAdjuster 给出的人类可读摘要

        位置: 屏幕中央偏上, 死因文字 + 副标题之间.
        内容: 死因分布 + 最长存活 + 本局策略建议.
        """
        w, _h = self.screen.get_width(), self.screen.get_height()
        summary = self.adjuster.suggestion_summary()
        # 用换行符断成长度适中的多行(每行 <= 40 字符, 适合 14px 字体 + 700 框)
        lines = _wrap_for_overlay(summary, max_chars_per_line=38)
        # 背景框
        box_w = 720
        line_h = 22
        box_h = line_h * len(lines) + 16
        box_x = (w - box_w) // 2
        box_y = self.screen.get_height() // 2 + 36  # 在副标题之下, 复盘之上
        bg = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
        bg.fill((0, 0, 0, 150))
        self.screen.blit(bg, (box_x, box_y))
        # 标题
        title_font = theme.get_font(15)
        title = title_font.render(
            "\u524d\u4e16\u9057\u8a00",  # "前世遗言"
            True, theme.COL_TEXT,
        )
        self.screen.blit(title, (box_x + 8, box_y + 2))
        # 正文行
        body_font = theme.get_font(14)
        for i, line in enumerate(lines):
            txt = body_font.render(line, True, theme.COL_TEXT)
            self.screen.blit(txt, (box_x + 8, box_y + 8 + (i + 1) * line_h - line_h + 4))


class _GameStateView:
    """ExperimenterPanel.draw 需要的轻量 game_state 视图"""

    def __init__(self, paused, time_multiplier, selected_entity_id, injected_instruction):
        self.paused = paused
        self.time_multiplier = time_multiplier
        self.selected_entity_id = selected_entity_id
        self.injected_instruction = injected_instruction


# ---------------------------------------------------------------------- #
# M5 lifecycle: 跨生命本地存储 + 生命 ID 计数
# ---------------------------------------------------------------------- #

# 死亡 → 自动重启的延迟 (毫秒). 给玩家读死亡原因 / 前世遗言的窗口.
_REVIVE_DELAY_MS = 2500

_LIVES_REL_PATH = os.path.join("saves", "lives.json")


def _lives_path() -> str:
    """saves/lives.json 相对 cwd 解析 — 主进程和测试都能找到"""
    return _LIVES_REL_PATH


def _next_life_state(
    store: "LivesStore",
    prev_life_id: int,
    base_thresholds: dict | None = None,
) -> dict:
    """纯函数: 给 store + 上次 life_id, 算出下一条生命的所有"前置状态".

    Returns dict:
        life_id:                int — 下一条 id
        wall_clock_start:       str — ISO 时间
        adjusted_thresholds:    dict — 跨生命调整后阈值 (Rule A)
        known_resources:        dict — 前世资源地图 (Rule B)
    """
    from src.lifecycle.adaptation import StrategyAdjuster
    if base_thresholds is None:
        from src.ai.controller import FakeAIController
        base_thresholds = {
            "thirst": FakeAIController.THIRST_THRESHOLD,
            "hunger": FakeAIController.HUNGER_THRESHOLD,
            "energy": FakeAIController.ENERGY_THRESHOLD,
        }
    adjuster = StrategyAdjuster(store)
    new_id = (store.last().life_id + 1) if store.lives else (prev_life_id + 1)
    return {
        "life_id": new_id,
        "wall_clock_start": now_iso(),
        "adjusted_thresholds": adjuster.adjusted_thresholds(base_thresholds),
        "known_resources": adjuster.known_resource_positions(),
    }


def _history_tail(history: list, n: int = 10) -> list:
    """截取 world.history 最后 n 条, 转成 JSON-friendly dict 列表"""
    out = []
    for h in history[-n:]:
        out.append({
            "tick": h.get("tick"),
            "action_name": h.get("action_name"),
            "params": h.get("params") or {},
            "status": h.get("status"),
        })
    return out


def _gather_seen_resources(world) -> dict:
    """聚合本局见过的所有实体位置(分类型); 不区分是否被消耗, 只看 '见到过'."""
    out: dict = {}
    for e in world.entities:
        bucket = out.setdefault(e.type, set())
        bucket.add(tuple(e.pos))
    # 也把 player.memory 里 remember_location 收集的也算
    for entry in world.player.memory:
        mem_type = entry.get("type")
        mem_pos = entry.get("pos")
        if not mem_type or not mem_pos:
            continue
        bucket = out.setdefault(mem_type, set())
        bucket.add(tuple(mem_pos))
    return {k: sorted(v) for k, v in out.items()}


def _wrap_for_overlay(text: str, max_chars_per_line: int = 38) -> list[str]:
    """把长文本按"先句号断开, 再按字数折行"切成短行数组. 给 pygame 死亡覆盖层用.

    与一般换行算法不同: 中文无空格, 因此以"。" / "！" / "？"作首断点, 然后按字数切.
    输出: 长度近似 = max_chars_per_line 的若干短字符串列表.
    """
    # 第 1 步: 按中文标点断开
    pieces: list[str] = []
    buf = ""
    for ch in text:
        buf += ch
        if ch in ("\u3002", "\uff01", "\uff1f", "\n"):  # 。！？
            pieces.append(buf.strip())
            buf = ""
    if buf.strip():
        pieces.append(buf.strip())

    # 第 2 步: 每片再按 max_chars_per_line 切 (硬折)
    out: list[str] = []
    for piece in pieces:
        if len(piece) <= max_chars_per_line:
            out.append(piece)
        else:
            # 切 N 段
            for i in range(0, len(piece), max_chars_per_line):
                out.append(piece[i : i + max_chars_per_line])
    return out if out else [""]  # 保证至少一行


def main():
    args = parse_args()
    Game(args).run()


def _format_history_line(h: dict) -> str:
    """把 history dict 格式化为单行可读文本,用于 Game Over 复盘面板"""
    tick = h.get("tick", "?")
    action = h.get("action_name", "?")
    params = h.get("params") or {}
    param_str = ""
    if isinstance(params, dict) and params:
        # 简短: dir / type / item_id 取第一个键
        for key in ("dir", "type", "item_id"):
            if key in params:
                param_str = f"({params[key]})"
                break
    h_val = h.get("hunger", "-")
    t_val = h.get("thirst", "-")
    e_val = h.get("energy", "-")
    status = h.get("status", "")
    reason = h.get("reason", "")
    if status == "executed":
        tag = "ok"
    elif status == "blocked":
        tag = "blk"
    elif status == "failed":
        tag = f"fail:{reason}" if reason else "fail"
    else:
        tag = status or "?"
    return f"t={tick:<5} {action}{param_str:<10} H:{h_val:<5} T:{t_val:<5} E:{e_val:<5} {tag}"


if __name__ == "__main__":
    main()
