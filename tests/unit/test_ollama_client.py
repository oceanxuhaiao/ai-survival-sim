"""OllamaClient 单元测试(mock requests.post)"""

import pytest
from unittest.mock import patch, MagicMock

from src.ollama_client import OllamaClient


def test_ollama_chat_success():
    client = OllamaClient(base_url="http://localhost:11434", model="gemma2:2b")
    fake_resp = MagicMock()
    fake_resp.json.return_value = {
        "message": {"role": "assistant", "content": '{"action":"wait","params":{}}'}
    }
    fake_resp.raise_for_status.return_value = None
    with patch("src.ollama_client.requests.post", return_value=fake_resp) as p:
        result = client.chat([{"role": "system", "content": "x"}])
    assert result == '{"action":"wait","params":{}}'
    p.assert_called_once()
    # 验证 payload
    args, kwargs = p.call_args
    assert kwargs["json"]["model"] == "gemma2:2b"
    assert kwargs["json"]["format"] == "json"
    assert kwargs["json"]["stream"] is False
    assert kwargs["json"]["options"]["temperature"] == 0.7
    assert kwargs["json"]["options"]["num_ctx"] == 2048
    assert kwargs["timeout"] == 60.0


def test_ollama_chat_timeout_raises():
    import requests
    client = OllamaClient(base_url="http://localhost:11434", model="gemma2:2b",
                          timeout_sec=0.1)
    with patch("src.ollama_client.requests.post", side_effect=requests.Timeout):
        with pytest.raises(requests.Timeout):
            client.chat([{"role": "system", "content": "x"}])
