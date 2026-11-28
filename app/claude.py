"""Claude API 호출: 시스템 프롬프트 + 사용자 메시지를 보내고 JSON을 받는다.

요청은 먼저 dict 하나로 만들고(화면에 그대로 보여 주려고), 그 dict를 SDK에 넘긴다.
"""

import json
import time

import anthropic

from . import config
from .prompts import PLAN_SCHEMA

# 거절(refusal)되면 Anthropic이 고른 다른 모델로 서버에서 한 번 더 시도하게 하는 옵션.
# 이 모델들만 지원한다 (Haiku에는 없다)
FALLBACK_MODELS = {"claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5", "claude-fable-5-1"}

# 100만 토큰당 달러 (입력, 출력). 2026-11 기준이며 바뀔 수 있다.
# 캐시에서 읽은 입력은 입력 단가의 0.1배, 캐시에 쓴 입력은 1.25배
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}

_client: anthropic.Anthropic | None = None


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # ANTHROPIC_API_KEY 를 .env 또는 환경 변수에서 읽는다
    return _client


def build_request(system: str, user: str, model: str = config.CLAUDE_MODEL) -> dict:
    request = {
        "model": model,
        "max_tokens": 16000,
        # 시스템 프롬프트 끝에 캐시 표시: 똑같은 시스템 프롬프트가 다시 오면 싸게 읽는다
        "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": user}],
        "output_config": {
            "effort": "low",  # 고르고 값만 채우는 일이라 깊게 생각할 필요가 없다
            "format": {"type": "json_schema", "schema": PLAN_SCHEMA},  # 이 모양의 JSON만 돌려받는다
        },
    }
    if model in FALLBACK_MODELS:
        request["betas"] = ["server-side-fallback-2026-07-01"]
        request["fallbacks"] = "default"
    return request


class ClaudeError(RuntimeError):
    pass


def send(request: dict) -> dict:
    """요청을 보내고 {plan, response, ms}를 돌려준다."""
    started = time.perf_counter()
    try:
        resp = client().beta.messages.create(**request)
    except anthropic.AuthenticationError as e:
        raise ClaudeError("API 키가 맞지 않습니다. .env의 ANTHROPIC_API_KEY를 확인하세요") from e
    except anthropic.RateLimitError as e:
        raise ClaudeError("요청 한도에 걸렸습니다. 잠시 뒤 다시 시도하세요") from e
    except anthropic.APIStatusError as e:
        raise ClaudeError(f"API 오류 {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise ClaudeError("Claude API에 연결하지 못했습니다 (네트워크 확인)") from e
    except anthropic.AnthropicError as e:  # 키가 아예 없을 때 등
        raise ClaudeError(f"Claude 클라이언트 오류: {e}. .env의 ANTHROPIC_API_KEY를 확인하세요") from e
    ms = (time.perf_counter() - started) * 1000

    if resp.stop_reason == "refusal":
        raise ClaudeError("모델이 이 질문의 처리를 거절했습니다")
    if resp.stop_reason == "max_tokens":
        raise ClaudeError("응답이 길이 한도에서 잘렸습니다")

    # 구조화 출력을 쓰면 text 블록 하나에 스키마대로 된 JSON 글자가 온다
    text = next(b.text for b in resp.content if b.type == "text")
    u = resp.usage
    usage = {
        "input_tokens": u.input_tokens,  # 캐시를 거치지 않은 입력
        "cache_creation_input_tokens": u.cache_creation_input_tokens or 0,  # 이번에 캐시에 쓴 입력
        "cache_read_input_tokens": u.cache_read_input_tokens or 0,  # 캐시에서 읽은 입력
        "output_tokens": u.output_tokens,  # 생각(thinking) + JSON
    }
    return {
        "plan": json.loads(text),
        "response": {
            "id": resp.id,
            "model": resp.model,
            "stop_reason": resp.stop_reason,
            "usage": usage,
            "text": text,
        },
        "ms": round(ms),
        "cost_usd": cost(resp.model, usage),
    }


def cost(model: str, usage: dict) -> float | None:
    price = PRICES.get(model)
    if not price:
        return None
    p_in, p_out = price
    dollars = (
        usage["input_tokens"] * p_in
        + usage["cache_creation_input_tokens"] * p_in * 1.25
        + usage["cache_read_input_tokens"] * p_in * 0.1
        + usage["output_tokens"] * p_out
    ) / 1_000_000
    return round(dollars, 6)
