"""状态定义模块。

定义 LangGraph 图的状态结构（TypedDict），是整个系统的数据契约。
包含主图状态 ProposalState 和章节子图状态 ChapterSubgraphState。
"""

from typing import Annotated, Any

from langgraph.graph import MessagesState
from langgraph.managed import IsLastStep


def _merge_chapters(
    existing: dict[str, dict[str, Any]],
    updates: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """合并 chapters 字典：保留已有章节，仅更新/新增传入的章节。

    LangGraph 默认对 dict 使用覆盖行为，会导致逐章节生成时
    之前章节数据被后续章节覆盖。本函数作为 Annotated reducer
    确保每次返回只含当前章节的 dict 也能正确累积所有章节。
    """
    if not existing:
        return updates if updates else {}
    if not updates:
        return existing
    merged = dict(existing)
    merged.update(updates)
    return merged


class ChapterData:
    """单个章节的数据结构。

    Attributes:
        draft: 当前草稿内容（Markdown 格式）
        version: 版本号，每次修改递增
        draft_history: 历史版本存档，每项为 {"version": int, "draft": str}
        conversation_history: 用户与系统的对话历史
        approved: 是否已通过审核
    """

    def __init__(self) -> None:
        self.draft: str = ""
        self.version: int = 0
        self.draft_history: list[dict[str, str | int]] = []
        self.conversation_history: list[dict[str, str]] = []
        self.approved: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "draft": self.draft,
            "version": self.version,
            "draft_history": self.draft_history,
            "conversation_history": self.conversation_history,
            "approved": self.approved,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ChapterData":
        chapter = cls()
        chapter.draft = data.get("draft", "")
        chapter.version = data.get("version", 0)
        chapter.draft_history = data.get("draft_history", [])
        chapter.conversation_history = data.get("conversation_history", [])
        chapter.approved = data.get("approved", False)
        return chapter


class ProposalState(MessagesState):
    """主图状态 — 基金申请书撰写全流程的数据容器。

    分层设计：
    - 用户输入层: user_input, research_topic, keywords
    - 章节数据层: chapters (dict[章节编号 -> ChapterData.to_dict()])
    - 流控层: current_chapter, completed_chapters, all_chapters_complete, next_action
    - 中断层: interrupt_payload (当前待审核的草稿信息)
    - 终稿层: full_proposal, global_review_feedback, global_review_approved
    """

    # 用户输入层
    user_input: str
    research_topic: str
    keywords: list[str]

    # 章节数据层（使用合并 reducer，避免逐章节生成时覆盖之前数据）
    chapters: Annotated[dict[str, dict[str, Any]], _merge_chapters]

    # 流控层
    current_chapter: str
    completed_chapters: list[str]
    all_chapters_complete: bool
    next_action: str

    # 中断层
    interrupt_payload: dict[str, Any]

    # 终稿层
    full_proposal: str
    global_review_feedback: str
    global_review_approved: bool
    global_route_target: str

    # LangGraph 内置
    is_last_step: IsLastStep


class ChapterSubgraphState(MessagesState):
    """章节子图状态 — 参数化复用，服务于 8 个章节。

    必须包含子图节点需要读取的所有主图字段（共享键模式），
    否则数据无法从主图传入子图。
    """

    # ── 从主图继承的字段（必须在此声明才能传入子图） ──
    research_topic: str
    keywords: list[str]
    chapters: Annotated[dict[str, dict[str, Any]], _merge_chapters]
    completed_chapters: list[str]
    all_chapters_complete: bool

    # ── 子图专用字段 ──
    current_chapter: str
    chapter_draft: str
    user_decision: str
    chapter_approved: bool
    route_target: str

    # LangGraph 内置
    is_last_step: IsLastStep
