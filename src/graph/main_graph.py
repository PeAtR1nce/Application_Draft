"""主图组装模块。

编排完整流程：
START → parse_intent → retrieve_papers → route_next_chapter
                                              │
                                    ┌─────────┴─────────┐
                                    │                    │
                              chapter_subgraph    finalize_proposal
                                    │                    │
                                    ▼                    ▼
                           route_next_chapter      global_review
                                                        │
                                                  ┌─────┴─────┐
                                              approved    not_approved
                                                  │         │
                                                END  process_global_feedback
                                                          │
                                                          ▼
                                                  route_next_chapter
"""

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from src.graph.nodes import (
    finalize_proposal_node,
    global_review_node,
    parse_intent_node,
    process_global_feedback_node,
    retrieve_papers_node,
    route_next_chapter_node,
)
from src.graph.subgraph import build_chapter_subgraph
from src.state.schemas import ProposalState


def build_main_graph() -> object:
    """构建并编译主图。

    主图包含：
    - 解析意图、文献检索、章节循环路由、整合全文、终审等节点
    - 章节子图作为一个复合节点注册
    - 终审后的反馈处理路径

    Returns:
        编译后的主图，支持中断恢复和检查点
    """
    builder = StateGraph(ProposalState)

    # ── 注册子图 ──
    chapter_subgraph = build_chapter_subgraph()
    builder.add_node("chapter_subgraph", chapter_subgraph)

    # ── 注册主图节点 ──
    builder.add_node("parse_intent", parse_intent_node)
    builder.add_node("retrieve_papers", retrieve_papers_node)
    builder.add_node("route_next_chapter", route_next_chapter_node)
    builder.add_node("finalize_proposal", finalize_proposal_node)
    builder.add_node("global_review", global_review_node)
    builder.add_node("process_global_feedback", process_global_feedback_node)

    # ── 连接边 ──
    builder.add_edge(START, "parse_intent")
    builder.add_edge("parse_intent", "retrieve_papers")
    builder.add_edge("retrieve_papers", "route_next_chapter")

    # route_next_chapter 的条件路由
    builder.add_conditional_edges(
        "route_next_chapter",
        _route_from_next_chapter,
        {
            "chapter_subgraph": "chapter_subgraph",
            "finalize_proposal": "finalize_proposal",
        },
    )

    # 子图完成后回到路由节点，循环处理下一个章节
    builder.add_edge("chapter_subgraph", "route_next_chapter")

    # 整合全文 → 终审
    builder.add_edge("finalize_proposal", "global_review")

    # 终审条件路由
    builder.add_conditional_edges(
        "global_review",
        _route_from_global_review,
        {
            "end": END,
            "process_global_feedback": "process_global_feedback",
        },
    )

    # 反馈处理 → 回到章节路由，重新修订相关章节
    builder.add_edge("process_global_feedback", "route_next_chapter")

    # ── 编译 ──
    checkpointer = MemorySaver()
    graph = builder.compile(
        checkpointer=checkpointer,
        # 在 global_review 节点之前注册中断
        # （子图的 review_node 中断会自动冒泡，无需在此注册）
        interrupt_before=["global_review"],
    )

    return graph


def _route_from_next_chapter(state: dict) -> str:
    """读取 route_next_chapter_node 输出的 next_action 决定目标节点。"""
    return state.get("next_action", "finalize_proposal")


def _route_from_global_review(state: dict) -> str:
    """读取 global_review_node 输出的 global_route_target 决定目标。"""
    return state.get("global_route_target", "process_global_feedback")