"""商汤逐模型兼容策略：仅修正已验证的问题，不改变未知模型的请求。

2026-12-24 按当前 /models 清单清理：已下线的 glm-5.2 / deepseek-v4-flash
不再保留策略；sensenova-6.8-flash 的上游上下文元数据已修正为 1048576，
原先的本地覆盖也一并移除。OpenAI 聊天参数与 Anthropic thinking 语义不同，
本模块不处理后者。
"""
from __future__ import annotations

from typing import Any

REASONING_EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
MODEL_REASONING_EFFORTS = {
    "glm-5.3": ("low", "high", "max"),
    "sensenova-6.8-flash": REASONING_EFFORTS,
    "sensenova-6.8-flash-lite": REASONING_EFFORTS,
    # 未确认的档位不发送；不要把某个模型的映射推广到其他模型。
    "kimi-k3": REASONING_EFFORTS[:-1],
    "deepseek-flash": ("none", "minimal", "low", "medium", "high", "max"),
}


def _model_id(value: Any) -> str:
    return value.strip().lower() if isinstance(value, str) else ""


def apply_chat_model_policy(payload: dict[str, Any]) -> dict[str, Any]:
    """在最终模型确定后原地修正 OpenAI Chat 参数；不补缺省字段。"""
    model = _model_id(payload.get("model"))
    vocab = MODEL_REASONING_EFFORTS.get(model)
    if vocab is not None and "reasoning_effort" in payload:
        raw = payload["reasoning_effort"]
        effort = raw.strip().lower() if isinstance(raw, str) else ""
        if effort == "off":
            effort = "none"
        if effort not in REASONING_EFFORTS:
            payload.pop("reasoning_effort")
        elif effort in vocab:
            payload["reasoning_effort"] = effort
        elif effort in ("xhigh", "max"):
            payload["reasoning_effort"] = vocab[-1]
        else:
            rank = REASONING_EFFORTS.index(effort)
            candidates = [v for v in vocab if REASONING_EFFORTS.index(v) <= rank]
            payload["reasoning_effort"] = candidates[-1] if candidates else vocab[0]
    if model == "kimi-k3" and "temperature" in payload:
        payload["temperature"] = 1
    return payload
