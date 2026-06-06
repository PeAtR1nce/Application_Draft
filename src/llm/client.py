"""LLM 调用封装模块。

基于 langchain-openai 封装 DashScope（通义千问）的 OpenAI 兼容 API 调用，
提供统一的同步和异步调用接口。
"""

from langchain_openai import ChatOpenAI

from src.config.settings import LLM_API_KEY, LLM_BASE_URL, LLM_MAX_TOKENS, LLM_MODEL, LLM_TEMPERATURE


def get_llm(
    model: str = LLM_MODEL,
    temperature: float = LLM_TEMPERATURE,
    max_tokens: int = LLM_MAX_TOKENS,
    **kwargs: object,
) -> ChatOpenAI:
    """获取 LLM 实例。

    Args:
        model: 模型名称，默认 qwen3.6-plus
        temperature: 温度参数，控制输出随机性
        max_tokens: 最大输出 token 数
        **kwargs: 其他传递给 ChatOpenAI 的参数

    Returns:
        ChatOpenAI: 配置好的 LLM 实例
    """
    return ChatOpenAI(
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        api_key=LLM_API_KEY,
        base_url=LLM_BASE_URL,
        **kwargs,
    )
