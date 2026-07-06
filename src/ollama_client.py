"""Ollama HTTP 客户端"""

import requests


class OllamaClient:
    """轻量封装 Ollama /api/chat + /api/tags"""

    def __init__(self, base_url: str = "http://localhost:11434",
                 model: str = "gemma2:2b", timeout_sec: float = 60.0):
        self.base_url = base_url
        self.model = model
        self.timeout_sec = timeout_sec

    def chat(self, messages: list) -> str:
        """发送对话请求,返回 assistant 的 content 文本"""
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model,
            "messages": messages,
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.7, "num_ctx": 2048},
        }
        resp = requests.post(url, json=payload, timeout=self.timeout_sec)
        resp.raise_for_status()
        data = resp.json()
        return data["message"]["content"]

    def health_check(self) -> bool:
        """检查 ollama 服务是否在线(/api/tags)"""
        try:
            r = requests.get(f"{self.base_url}/api/tags", timeout=2)
            return r.status_code == 200
        except Exception:
            return False
