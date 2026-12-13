"""DeepSeek 客户端：真实调用 chat/completions。
职责单一：只负责请求与重试，不做业务裁剪与提示词组装。"""
import json
import urllib.request
import urllib.error
from .. import config


class LLMError(RuntimeError):
    pass


class DeepSeekClient:
    def __init__(self, api_key=None, base_url=None, model=None,
                 max_tokens=None, timeout=None):
        self.api_key = api_key or config.AI_API_KEY
        self.base_url = (base_url or config.AI_BASE_URL).rstrip("/")
        self.model = model or config.AI_MODEL
        self.max_tokens = max_tokens or config.AI_MAX_TOKENS
        self.timeout = timeout or config.AI_TIMEOUT

    def chat(self, messages: list[dict], max_tokens: int | None = None,
             temperature: float = 0.2, retries: int = 0) -> str:
        if not self.api_key:
            raise LLMError("未配置 TFA_AI_API_KEY，无法进行模型解读")
        body = json.dumps({
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens or self.max_tokens,
            "stream": False,
        }).encode("utf-8")
        url = f"{self.base_url}/chat/completions"
        last_err = None
        for attempt in range(retries + 1):
            try:
                req = urllib.request.Request(url, data=body, method="POST", headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}"})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                choice = (data.get("choices") or [{}])[0]
                self.last_usage = data.get("usage") or {}
                self.truncated = choice.get("finish_reason") == "length"
                content = choice.get("message", {}).get("content", "")
                if not content:
                    raise LLMError("模型返回为空")
                return content.strip()
            except urllib.error.HTTPError as e:
                detail = {401:"模型鉴权失败，请检查服务端 AI 密钥",403:"模型服务拒绝访问，请检查访问权限",429:"模型服务额度不足或请求过多，请稍后手动重试"}.get(e.code, f"模型服务暂时不可用（HTTP {e.code}），请稍后手动重试")
                last_err = LLMError(detail)
                if e.code < 500:
                    break
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                last_err = LLMError("模型连接失败或请求超时，请稍后点击重试")
            except LLMError as e:
                last_err = e
        raise last_err or LLMError("DeepSeek 调用失败")
