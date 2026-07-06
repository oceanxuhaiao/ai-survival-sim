"""Lifecycle: 跨生命持久化 — 死亡记录 + 策略调整

设计目的: 让 AI 跨死亡累积经验
- Life: 一次完整生命的数据(死因/时长/见过的资源/最后 N 决策)
- LivesStore: 跨 Game 实例的本地存储(项目 saves/lives.json)
- Adaptation (在 adaptation.py): 根据历史调整本局 AI 阈值/优先级
"""
