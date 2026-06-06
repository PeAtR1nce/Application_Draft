"""状态定义模块。

定义 LangGraph 图的状态结构（TypedDict），是整个系统的数据契约。
包含主图状态 ProposalState 和章节子图状态 ChapterSubgraphState。
"""

from typing import Any

from langgraph.graph import MessagesState
from langgraph.managed import IsLastStep


class ChapterData:
    """单个章节的数据结构。

    Attributes:
        draft: 当前草稿内容（Markdown 格式）
        version: 版本号，每次修改递增
        conversation_history: 用户与系统的对话历史
        approved: 是否已通过审核
    """

    def __init__(self) -> None:
        self.draft: str = ""
        self.version: int = 0
        self.conversation_history: list[dict[str, str]] = []
        self.approved: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "draft": self.draft,
            "version": self.version,
            "conversation_history": self.conversation_history,
            "approved": self.approved,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ChapterData":
        chapter = cls()
        chapter.draft = data.get("draft", "")
        chapter.version = data.get("version", 0)
        chapter.conversation_history = data.get("conversation_history", [])
        chapter.approved = data.get("approved", False)
        return chapter


class ProposalState(MessagesState):
    """主图状态 — 基金申请书撰写全流程的数据容器。

    分层设计：
    - 用户输入层: user_input, research_topic, keywords
    - 文献层: papers, formatted_references
    - 章节数据层: chapters (dict[章节编号 -> ChapterData.to_dict()])
    - 流控层: current_chapter, completed_chapters, all_chapters_complete, next_action
    - 中断层: interrupt_payload (当前待审核的草稿信息)
    - 终稿层: full_proposal, global_review_feedback, global_review_approved
    """

    # 用户输入层
    user_input: str
    research_topic: str
    keywords: list[str]

    # 文献层
    papers: list[dict[str, Any]]
    formatted_references: str

    # 章节数据层
    chapters: dict[str, dict[str, Any]]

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

    # LangGraph 内置
    is_last_step: IsLastStep


class ChapterSubgraphState(MessagesState):
    """章节子图状态 — 参数化复用，服务于 8 个章节。

    使用与主图相同的 key 名（共享键模式），
    这样子图输出能直接传播回主图状态。
    """

    # 当前处理的章节编号
    current_chapter: str

    # 章节草稿
    chapter_draft: str

    # 对话历史（MessagesState 已提供 messages）
    # 用户审核决定
    user_decision: str

    # 是否已完成
    chapter_approved: bool

    # LangGraph 内置
    is_last_step: IsLastStep
