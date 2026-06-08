"""意图解析服务。

使用 LLM 从用户的自然语言输入中提取研究主题和关键词。
包含 JSON 解析的稳健处理和 LLM 调用的错误兜底。
"""

import json

from src.llm.client import get_llm
from src.config.settings import LLM_MODEL


def _strip_json_content(content: str) -> str:
    """从 LLM 返回文本中提取纯 JSON 内容。

    处理各种包裹格式：markdown 代码块、前后多余文字等。
    """
    content = content.strip()

    # 处理 markdown 代码块包裹
    if content.startswith("```"):
        parts = content.split("```")
        # 取第二个部分（代码块内容）
        if len(parts) >= 2:
            content = parts[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()

    # 尝试找到 JSON 对象的边界（{ ... })
    start = content.find("{")
    end = content.rfind("}")
    if start != -1 and end != -1 and end > start:
        content = content[start:end + 1]

    return content


def parse_intent(user_input: str) -> dict[str, str | list[str]]:
    """从用户输入中提取研究主题和关键词。

    Args:
        user_input: 用户的自然语言描述（如"我想申请一个关于AI在医疗影像
                    中应用的国家自然科学基金项目..."）

    Returns:
        {
            "research_topic": "研究主题的简短描述",
            "keywords": ["关键词1", "关键词2", "关键词3"]
        }

    Raises:
        RuntimeError: LLM 调用失败或 JSON 解析失败时抛出
    """
    print("开始解析用户意图...")
    llm = get_llm(model=LLM_MODEL, temperature=0.3)
    print("LLM 客户端初始化完成。")
    system_prompt = (
        "你是一个专业的科研项目分析助手。你的任务是从用户的描述中提取：\n"
        "1. research_topic：一句话概括研究主题（不超过30字）\n"
        "2. keywords：3-5个关键词，用于文献检索（用逗号分隔）\n\n"
        "请以严格的 JSON 格式返回，不要包含任何其他文字。\n"
        '格式：{"research_topic": "...", "keywords": ["词1", "词2", "词3"]}'
    )

    human_prompt = f"用户输入：\n{user_input}"

    try:
        print("开始调用 LLM 进行意图解析...")
        response = llm.invoke([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": human_prompt},
        ])
        print("LLM 调用完成。")
    except Exception as e:
        raise RuntimeError(f"LLM 意图解析调用失败: {e}")

    # 解析 LLM 返回的 JSON
    content = _strip_json_content(response.content)

    try:
        result = json.loads(content)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"LLM 返回的 JSON 解析失败: {e}\n原始内容: {content}")

    # 确保返回值格式正确
    research_topic = result.get("research_topic", "")
    keywords = result.get("keywords", [])

    if not research_topic:
        research_topic = user_input[:50]
    if not keywords:
        keywords = user_input.split()[:5]
    print("用户意图解析完成。")
    return {
        "research_topic": research_topic,
        "keywords": keywords,
    }