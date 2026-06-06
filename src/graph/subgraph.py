"""章节子图组装模块。

参数化章节子图：一个子图服务于 8 个章节。
子图流程：generate_draft → review_node(interrupt) → route_decision
                                    ├─ "通过" → mark_chapter_complete → END
                                    └─ "修改" → revise_draft → review_node（循环）
"""

from langgraph.graph import END, START, StateGraph

from src.graph.nodes import (
    generate_draft_node,
    mark_chapter_complete_node,
    review_node,
    revise_draft_node,
    route_decision_node,
)
from src.state.schemas import ChapterSubgraphState


def build_chapter_subgraph() -> object:
    """构建并编译章节子图。

    子图结构：
        START → generate_draft → review_node(interrupt) → route_decision
                                                          ├─ "通过" → mark_complete → END
                                                          └─ "修改" → revise_draft → review_node

    Returns:
        编译后的子图，可作为主图的一个节点注册
    """
    builder = StateGraph(ChapterSubgraphState)

    # 注册节点
    builder.add_node("generate_draft", generate_draft_node)
    builder.add_node("review_node", review_node)
    builder.add_node("route_decision", route_decision_node)
    builder.add_node("mark_chapter_complete", mark_chapter_complete_node)
    builder.add_node("revise_draft", revise_draft_node)

    # 连接边
    builder.add_edge(START, "generate_draft")
    builder.add_edge("generate_draft", "review_node")
    builder.add_edge("review_node", "route_decision")

    # 条件边：根据 route_decision_node 输出的 route_target 决定下一节点
    builder.add_conditional_edges(
        "route_decision",
        _route_from_decision,
        {
            "mark_chapter_complete": "mark_chapter_complete",
            "revise_draft": "revise_draft",
        },
    )

    builder.add_edge("revise_draft", "review_node")
    builder.add_edge("mark_chapter_complete", END)

    return builder.compile()


def _route_from_decision(state: dict) -> str:
    """从路由决策节点的状态中提取目标节点名称。"""
    return state.get("route_target", "mark_chapter_complete")
