"""节点函数模块。

包含主图和子图的所有节点函数：
- 子图节点：generate_draft_node, review_node, route_decision_node,
             mark_chapter_complete_node, revise_draft_node
- 主图节点：parse_intent_node, retrieve_papers_node,
             route_next_chapter_node, finalize_proposal_node,
             global_review_node, process_global_feedback_node
"""

import json as _json
from typing import Any

from langgraph.types import interrupt

from src.config.settings import (
    CHAPTER_ORDER,
    CHAPTER_SUMMARY_MAX_CHARS,
    CONVERSATION_COMPACT_THRESHOLD,
    LLM_MODEL,
)
from src.llm.client import get_llm
from src.prompts.chapter_prompts import get_chapter_prompt
from src.prompts.system_prompts import (
    CHAPTER_WRITER_SYSTEM,
    GLOBAL_REVIEW_SYSTEM,
    REVISION_SYSTEM,
)
from src.services.intent_parser import parse_intent
from src.services.paper_retrieval import format_references, search_papers
from src.state.schemas import ChapterData


# ═══════════════════════════════════════════
# 子图节点（章节生成-审核循环）
# ═══════════════════════════════════════════

def generate_draft_node(state: dict[str, Any]) -> dict[str, Any]:
    """生成章节初稿。

    根据当前章节编号，组装 prompt 并调用 LLM 生成草稿。
    包含错误处理：LLM 调用失败时返回提示信息。
    """
    chapter_id = state.get("current_chapter", "1")
    research_topic = state.get("research_topic", "")
    keywords = state.get("keywords", [])
    formatted_references = state.get("formatted_references", "")
    chapters = state.get("chapters", {})

    # Token 控制：限制参考文献长度，避免超长输入
    if len(formatted_references) > 3000:
        formatted_references = formatted_references[:3000] + "\n...（参考文献过长，已截断）"

    # 生成已写章节摘要
    chapter_summaries = _build_chapter_summaries(chapters, chapter_id)

    # 组装 prompt
    prompt = get_chapter_prompt(
        chapter_id=chapter_id,
        research_topic=research_topic,
        keywords=", ".join(keywords),
        formatted_references=formatted_references,
        chapter_summaries=chapter_summaries,
    )

    # 调用 LLM（含错误处理）
    try:
        llm = get_llm(model=LLM_MODEL, temperature=0.7)
        response = llm.invoke([
            {"role": "system", "content": CHAPTER_WRITER_SYSTEM},
            {"role": "user", "content": prompt},
        ])
        draft = response.content.strip()
    except Exception as e:
        draft = f"[生成失败，请重新审核或提供修改意见]\n错误信息：{e}"

    # 创建章节数据
    chapter_data = ChapterData()
    chapter_data.draft = draft
    chapter_data.version = 1
    chapter_data.conversation_history = [
        {"role": "system", "content": prompt},
        {"role": "assistant", "content": draft},
    ]

    return {
        "chapter_draft": draft,
        "chapters": {chapter_id: chapter_data.to_dict()},
    }


def review_node(state: dict[str, Any]) -> dict[str, Any]:
    """审核节点 — 调用 interrupt() 抛出草稿，等待用户决定。

    interrupt() 会暂停图执行，将控制权交还给调用方（Streamlit）。
    """
    chapter_id = state.get("current_chapter", "1")
    chapter_draft = state.get("chapter_draft", "")
    chapters = state.get("chapters", {})
    chapter_data = ChapterData.from_dict(chapters.get(chapter_id, {}))

    # 查找章节标题
    chapter_title = ""
    for cid, title in CHAPTER_ORDER:
        if cid == chapter_id:
            chapter_title = title
            break

    payload = {
        "type": "chapter_review",
        "chapter_id": chapter_id,
        "chapter_title": chapter_title,
        "draft": chapter_draft,
        "version": chapter_data.version,
        "conversation_history": chapter_data.conversation_history,
    }

    # 抛出中断，等待用户回复
    user_decision = interrupt(payload)

    return {
        "user_decision": user_decision,
        "interrupt_payload": payload,
    }


def route_decision_node(state: dict[str, Any]) -> dict[str, Any]:
    """解析用户决定，返回路由信息供条件边使用。

    Returns:
        包含 route_target 的 dict，由条件边读取决定下一节点
    """
    user_decision = state.get("user_decision", "").strip().lower()

    if user_decision in ("ok", "通过", "通过审核", "同意", "确认"):
        return {"route_target": "mark_chapter_complete"}
    else:
        return {"route_target": "revise_draft"}


def mark_chapter_complete_node(state: dict[str, Any]) -> dict[str, Any]:
    """标记章节已完成。"""
    chapter_id = state.get("current_chapter", "1")
    chapters = state.get("chapters", {})
    chapter_data = ChapterData.from_dict(chapters.get(chapter_id, {}))
    chapter_data.approved = True

    # 压缩对话历史（通过审核后不再需要完整历史）
    chapter_data.conversation_history = _compact_conversation_history(
        chapter_data.conversation_history
    )

    completed = list(state.get("completed_chapters", []))
    if chapter_id not in completed:
        completed.append(chapter_id)

    # 检查是否所有章节都完成
    all_complete = len(completed) >= len(CHAPTER_ORDER)

    return {
        "chapters": {chapter_id: chapter_data.to_dict()},
        "completed_chapters": completed,
        "all_chapters_complete": all_complete,
    }


def revise_draft_node(state: dict[str, Any]) -> dict[str, Any]:
    """根据用户修改意见修订草稿。

    修订前先压缩对话历史，避免 token 超限。
    """
    chapter_id = state.get("current_chapter", "1")
    user_decision = state.get("user_decision", "")
    chapters = state.get("chapters", {})
    chapter_data = ChapterData.from_dict(chapters.get(chapter_id, {}))

    # 压缩对话历史（超过阈值时压缩为摘要）
    chapter_data.conversation_history = _compact_conversation_history(
        chapter_data.conversation_history
    )

    # 组装修订 prompt
    revision_prompt = (
        f"【当前草稿（第 {chapter_data.version} 版）】\n\n"
        f"{chapter_data.draft}\n\n"
        f"【修改意见】\n{user_decision}\n\n"
        f"请根据修改意见修订上文。"
    )

    # 调用 LLM（含错误处理）
    try:
        llm = get_llm(model=LLM_MODEL, temperature=0.7)
        response = llm.invoke([
            {"role": "system", "content": REVISION_SYSTEM},
            {"role": "user", "content": revision_prompt},
        ])
        revised_draft = response.content.strip()
    except Exception as e:
        revised_draft = (
            f"{chapter_data.draft}\n\n"
            f"[修订失败，请重新审核或修改意见]\n"
            f"错误信息：{e}"
        )

    chapter_data.draft = revised_draft
    chapter_data.version += 1
    chapter_data.conversation_history.extend([
        {"role": "user", "content": user_decision},
        {"role": "assistant", "content": revised_draft},
    ])

    return {
        "chapter_draft": revised_draft,
        "chapters": {chapter_id: chapter_data.to_dict()},
    }


# ═══════════════════════════════════════════
# 主图节点
# ═══════════════════════════════════════════

def parse_intent_node(state: dict[str, Any]) -> dict[str, Any]:
    """解析用户意图，提取研究主题和关键词。

    包含错误处理：解析失败时使用原始输入作为主题。
    """
    user_input = state.get("user_input", "")

    try:
        result = parse_intent(user_input)
    except Exception as e:
        # 解析失败，使用原始输入作为兜底
        result = {
            "research_topic": user_input[:50],
            "keywords": user_input.split()[:5],
        }

    return {
        "research_topic": result["research_topic"],
        "keywords": result["keywords"],
    }


def retrieve_papers_node(state: dict[str, Any]) -> dict[str, Any]:
    """检索文献并格式化引用。

    包含错误处理：检索失败时返回空列表。
    """
    keywords = state.get("keywords", [])

    try:
        papers = search_papers(keywords)
    except Exception as e:
        papers = []

    formatted_refs = format_references(papers)

    return {
        "papers": papers,
        "formatted_references": formatted_refs,
    }


def route_next_chapter_node(state: dict[str, Any]) -> dict[str, Any]:
    """路由到下一个待完成的章节子图。

    查找第一个未完成的章节编号，设置 current_chapter 并返回路由目标。
    如果所有章节都完成，路由到 finalize_proposal。
    """
    completed = state.get("completed_chapters", [])

    # 找下一个未完成的章节
    next_chapter = None
    for chapter_id, _ in CHAPTER_ORDER:
        if chapter_id not in completed:
            next_chapter = chapter_id
            break

    if next_chapter is None:
        # 所有章节已完成
        return {"next_action": "finalize_proposal"}

    return {
        "current_chapter": next_chapter,
        "next_action": "chapter_subgraph",
    }


def finalize_proposal_node(state: dict[str, Any]) -> dict[str, Any]:
    """整合所有章节，生成完整的申请书。"""
    chapters = state.get("chapters", {})
    research_topic = state.get("research_topic", "")
    formatted_references = state.get("formatted_references", "")

    parts = []
    parts.append("# 国家自然科学基金申请书\n\n")
    parts.append(f"**研究主题**: {research_topic}\n\n")
    parts.append("---\n\n")

    for chapter_id, chapter_title in CHAPTER_ORDER:
        chapter_data = ChapterData.from_dict(chapters.get(chapter_id, {}))
        parts.append(f"## {chapter_title}\n\n")
        parts.append(f"{chapter_data.draft}\n\n")
        parts.append("---\n\n")

    if formatted_references:
        parts.append("## 参考文献\n\n")
        parts.append(formatted_references)
        parts.append("\n")

    full_proposal = "".join(parts)

    return {
        "full_proposal": full_proposal,
        "all_chapters_complete": True,
    }


def global_review_node(state: dict[str, Any]) -> dict[str, Any]:
    """终审节点 — 抛出全文，等待用户最终审核。

    如果用户通过，流程结束。
    如果用户给出修改意见，将反馈存入状态，供后续节点处理。
    """
    full_proposal = state.get("full_proposal", "")
    chapters = state.get("chapters", {})

    payload = {
        "type": "global_review",
        "full_proposal": full_proposal,
        "chapters": {
            cid: ChapterData.from_dict(data).to_dict()
            for cid, data in chapters.items()
        },
    }

    user_decision = interrupt(payload)

    # 用户决定
    decision_lower = user_decision.strip().lower() if isinstance(user_decision, str) else ""

    if decision_lower in ("ok", "通过", "通过审核", "同意", "确认"):
        return {
            "global_review_approved": True,
            "global_review_feedback": "",
            "global_route_target": "end",
        }
    else:
        return {
            "global_review_approved": False,
            "global_review_feedback": user_decision,
            "global_route_target": "process_global_feedback",
        }


def process_global_feedback_node(state: dict[str, Any]) -> dict[str, Any]:
    """处理终审反馈 — 解析修改意见，标记需要修订的章节。

    使用 LLM 从用户反馈中提取需要修订的章节编号，
    将这些章节标记为未完成（approved=False），
    并清除 full_proposal 以触发重新整合。
    包含错误处理：LLM 解析失败时默认修订所有章节。
    """
    feedback = state.get("global_review_feedback", "")
    chapters = state.get("chapters", {})

    # 使用 LLM 解析反馈，确定需要修订的章节
    try:
        llm = get_llm(model=LLM_MODEL, temperature=0.3)
        parse_prompt = (
            "请分析以下终审修改意见，确定需要修订的章节编号。\n"
            "章节编号对照：\n"
            "1 = 立项依据\n"
            "2 = 研究目标\n"
            "3 = 拟解决的关键科学问题\n"
            "4 = 研究内容\n"
            "5 = 技术路线\n"
            "6 = 特色与创新点\n"
            "7 = 年度研究计划及预期成果\n"
            "8 = 研究基础\n\n"
            f"修改意见：\n{feedback}\n\n"
            "请以 JSON 格式返回需要修订的章节编号列表。\n"
            '格式：{"chapters_to_revise": ["3", "5"]}\n'
            "如果意见涉及全局修改，返回所有章节编号。"
        )

        response = llm.invoke([
            {"role": "system", "content": "你是JSON输出助手，只返回JSON，不返回其他内容。"},
            {"role": "user", "content": parse_prompt},
        ])

        content = response.content.strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()

        result = _json.loads(content)
        chapters_to_revise = result.get("chapters_to_revise", [])

    except (Exception, _json.JSONDecodeError):
        # LLM 调用或 JSON 解析失败，默认修订所有章节
        chapters_to_revise = [cid for cid, _ in CHAPTER_ORDER]

    # 将需要修订的章节标记为未完成
    updated_chapters = {}
    revised_completed = list(state.get("completed_chapters", []))

    for chapter_id in chapters_to_revise:
        if chapter_id in chapters:
            chapter_data = ChapterData.from_dict(chapters[chapter_id])
            chapter_data.approved = False
            updated_chapters[chapter_id] = chapter_data.to_dict()
            if chapter_id in revised_completed:
                revised_completed.remove(chapter_id)

    # 合入未修订章节的原始数据
    for chapter_id, data in chapters.items():
        if chapter_id not in updated_chapters:
            updated_chapters[chapter_id] = data

    return {
        "chapters": updated_chapters,
        "completed_chapters": revised_completed,
        "full_proposal": "",
        "global_review_feedback": feedback,
    }


# ═══════════════════════════════════════════
# 辅助函数
# ═══════════════════════════════════════════

def _build_chapter_summaries(
    chapters: dict[str, dict[str, Any]],
    current_chapter: str,
) -> str:
    """生成已写章节的摘要，供后续章节参考。

    摘要控制在 CHAPTER_SUMMARY_MAX_CHARS 字以内，防止 token 超限。
    """
    summaries = []
    for chapter_id, chapter_title in CHAPTER_ORDER:
        if chapter_id >= current_chapter:
            break
        chapter_data = ChapterData.from_dict(chapters.get(chapter_id, {}))
        if chapter_data.draft:
            summary = chapter_data.draft[:CHAPTER_SUMMARY_MAX_CHARS] + "..."
            summaries.append(f"【{chapter_title}】\n{summary}")

    if not summaries:
        return "（尚无已写章节）"

    return "\n\n".join(summaries)


def _compact_conversation_history(
    history: list[dict[str, str]],
) -> list[dict[str, str]]:
    """压缩对话历史。

    当对话条数超过 CONVERSATION_COMPACT_THRESHOLD 时，
    使用 LLM 将历史压缩为一条摘要，保留最近的交互记录。

    Args:
        history: 当前对话历史列表

    Returns:
        压缩后的对话历史（最多保留最近 2 条 + 摘要）
    """
    if len(history) <= CONVERSATION_COMPACT_THRESHOLD:
        return history

    # 保留最近 2 条交互
    recent = history[-2:]
    older = history[:-2]

    # 将旧历史压缩为摘要
    older_text = "\n".join(
        f"[{h['role']}]: {h['content'][:300]}" for h in older
    )

    try:
        llm = get_llm(model=LLM_MODEL, temperature=0.3)
        response = llm.invoke([
            {"role": "system", "content": "请将以下对话历史压缩为一条简短的摘要，保留关键修改要点。"},
            {"role": "user", "content": f"对话历史：\n{older_text}"},
        ])
        summary = response.content.strip()
    except Exception:
        # LLM 压缩失败，使用简单的文本截断兜底
        summary = "历史摘要：" + older_text[:500] + "..."

    # 返回：摘要 + 最近交互
    return [
        {"role": "system", "content": f"之前的对话摘要：{summary}"},
        *recent,
    ]