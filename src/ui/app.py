"""Streamlit 前端 — 国家自然科学基金申请书交互式撰写系统。

界面分 5 个阶段：
1. 输入阶段：用户输入研究描述
2. 文献检索展示：展示检索到的论文列表
3. 章节审核循环：核心界面 — 进度条 + 草稿展示 + 反馈输入框
4. 全文预览 + 终审
5. 导出：Markdown / Word 下载

与 LangGraph 的中断恢复对接：
- 图执行到 interrupt 点时暂停，通过 get_state() 获取中断 payload
- 用户审核后通过 Command(resume=...) 恢复图执行
- Streamlit rerun 时从 session_state 恢复上下文
"""

import streamlit as st
from langgraph.types import Command

from src.config.settings import CHAPTER_ORDER
from src.graph.main_graph import build_main_graph
from src.state.schemas import ChapterData


# ═══════════════════════════════════════════
# 初始化
# ═══════════════════════════════════════════

def init_session_state() -> None:
    """初始化 session_state 中的必要变量。"""
    defaults = {
        "graph": None,          # 编译后的主图实例
        "config": None,         # LangGraph 配置（thread_id 等）
        "stage": "input",       # 当前阶段
        "interrupt_data": None, # 当前中断的 payload 数据
        "user_input": "",       # 用户原始输入
        "research_topic": "",   # 解析后的研究主题
        "keywords": [],         # 解析后的关键词
        "papers": [],           # 检索到的论文列表
        "chapters": {},         # 章节完成数据
        "full_proposal": "",    # 完整申请书
        "completed_chapters": [],  # 已完成的章节编号列表
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def get_or_create_graph() -> object:
    """获取或创建主图实例（编译一次，复用）。"""
    if st.session_state.graph is None:
        st.session_state.graph = build_main_graph()
    return st.session_state.graph


def create_config() -> dict:
    """创建 LangGraph 运行配置。"""
    if st.session_state.config is None:
        import uuid
        thread_id = str(uuid.uuid4())
        st.session_state.config = {"configurable": {"thread_id": thread_id}}
    return st.session_state.config


# ═══════════════════════════════════════════
# 中断检测与处理
# ═══════════════════════════════════════════

def check_interrupt(graph: object, config: dict) -> dict | None:
    """检查图是否有中断，返回中断 payload 或 None。"""
    state_snapshot = graph.get_state(config)

    # 检查是否有中断任务
    for task in state_snapshot.tasks:
        if task.interrupts:
            return task.interrupts[0].value

    return None


def update_state_from_snapshot(graph: object, config: dict) -> None:
    """从图的状态快照更新 session_state。"""
    state_snapshot = graph.get_state(config)
    values = state_snapshot.values

    if values.get("research_topic"):
        st.session_state.research_topic = values["research_topic"]
    if values.get("keywords"):
        st.session_state.keywords = values["keywords"]
    if values.get("papers"):
        st.session_state.papers = values["papers"]
    if values.get("chapters"):
        st.session_state.chapters = values["chapters"]
    if values.get("completed_chapters"):
        st.session_state.completed_chapters = values["completed_chapters"]
    if values.get("full_proposal"):
        st.session_state.full_proposal = values["full_proposal"]


def run_graph_until_interrupt(input_data: dict | None = None, resume_value: str | None = None) -> None:
    """运行图直到遇到中断，更新 session_state。

    Args:
        input_data: 首次调用时传入的完整输入字典
        resume_value: 中断恢复时传入的用户决定
    """
    graph = get_or_create_graph()
    config = create_config()

    try:
        if resume_value is not None:
            # 从中断恢复
            graph.invoke(Command(resume=resume_value), config)
        elif input_data is not None:
            # 首次启动
            graph.invoke(input_data, config)
    except Exception as e:
        st.error(f"图执行出错: {e}")
        st.session_state.stage = "input"
        return

    # 更新状态
    update_state_from_snapshot(graph, config)

    # 检查中断
    interrupt_data = check_interrupt(graph, config)

    if interrupt_data:
        st.session_state.interrupt_data = interrupt_data
        if interrupt_data.get("type") == "chapter_review":
            st.session_state.stage = "chapter_review"
        elif interrupt_data.get("type") == "global_review":
            st.session_state.stage = "global_review"
    else:
        # 检查是否所有章节完成（图可能已经走到终点）
        state_snapshot = graph.get_state(config)
        values = state_snapshot.values
        if values.get("global_review_approved"):
            st.session_state.stage = "export"
        elif values.get("all_chapters_complete") and not values.get("global_review_approved", False):
            # 图可能还在执行中
            st.session_state.stage = "chapter_review"


# ═══════════════════════════════════════════
# 界面渲染
# ═══════════════════════════════════════════

def render_input_stage() -> None:
    """渲染输入阶段界面。"""
    st.header("📝 研究描述输入")
    st.markdown(
        "请输入您的研究方向描述，系统将自动解析研究主题和关键词，"
        "并检索相关文献供后续章节引用。"
    )

    user_input = st.text_area(
        "研究描述",
        placeholder="例如：我想申请一个关于深度学习在医学影像诊断中应用的国家自然科学基金项目，"
        "重点关注肺部CT图像的自动病灶检测与分类...",
        height=200,
    )

    if st.button("🚀 开始生成", type="primary", disabled=not user_input):
        st.session_state.user_input = user_input
        with st.spinner("正在解析研究主题和检索文献..."):
            run_graph_until_interrupt(
                input_data={"user_input": user_input, "chapters": {}}
            )
        st.rerun()


def render_papers_stage() -> None:
    """渲染文献检索结果展示（已内嵌到章节审核中，作为侧边信息）。"""
    st.header("📚 文献检索结果")
    st.markdown(f"**研究主题**: {st.session_state.research_topic}")
    st.markdown(f"**关键词**: {', '.join(st.session_state.keywords)}")

    papers = st.session_state.papers
    if papers:
        for i, paper in enumerate(papers, 1):
            with st.expander(f"[{i}] {paper.get('title', '未知标题')}"):
                st.markdown(f"**作者**: {paper.get('authors', '未知')}")
                st.markdown(f"**年份**: {paper.get('year', '未知')}")
                if paper.get("abstract"):
                    st.markdown(f"**摘要**: {paper['abstract'][:300]}...")
                if paper.get("url"):
                    st.markdown(f"[查看原文]({paper['url']})")
    else:
        st.info("未检索到相关文献。")


def render_chapter_review_stage() -> None:
    """渲染章节审核界面 — 核心交互界面。"""
    interrupt_data = st.session_state.interrupt_data
    if not interrupt_data:
        st.error("未检测到中断数据，请重新开始。")
        return

    chapter_id = interrupt_data.get("chapter_id", "?")
    chapter_title = interrupt_data.get("chapter_title", "未知章节")
    draft = interrupt_data.get("draft", "")
    version = interrupt_data.get("version", 1)

    # ── 进度条 ──
    completed = st.session_state.completed_chapters
    total = len(CHAPTER_ORDER)
    progress = len(completed) / total
    st.progress(progress, text=f"已完成 {len(completed)}/{total} 个章节")

    # ── 章节完成状态 ──
    status_cols = st.columns(total)
    for i, (cid, ctitle) in enumerate(CHAPTER_ORDER):
        with status_cols[i]:
            if cid in completed:
                st.success(f"✅ {ctitle[:6]}")
            elif cid == chapter_id:
                st.info(f"🔄 {ctitle[:6]}")
            else:
                st.empty()

    # ── 草稿展示 ──
    st.header(f"📖 {chapter_title}")
    st.caption(f"第 {version} 版草稿")

    st.markdown(draft)

    # ── 文献参考（侧边栏） ──
    with st.sidebar:
        st.subheader("📚 参考文献")
        if st.session_state.papers:
            for i, paper in enumerate(st.session_state.papers, 1):
                st.markdown(f"[{i}] {paper.get('title', '')}")
        else:
            st.info("未检索到文献")

        # 研究主题信息
        st.subheader("📋 基本信息")
        st.markdown(f"**研究主题**: {st.session_state.research_topic}")
        st.markdown(f"**关键词**: {', '.join(st.session_state.keywords)}")

    # ── 反馈输入 ──
    st.divider()
    st.subheader("💬 审核反馈")

    feedback = st.text_area(
        "修改意见",
        placeholder="如果满意请输入「通过」，"
        "如需修改请输入具体修改意见，例如：「第三段的论述不够充分，请补充实验数据支撑」",
        height=100,
    )

    col1, col2 = st.columns(2)

    with col1:
        if st.button("✅ 通过审核", type="primary"):
            with st.spinner("正在处理..."):
                run_graph_until_interrupt(resume_value="通过")
            st.rerun()

    with col2:
        if st.button("🔄 提交修改意见", disabled=not feedback):
            with st.spinner("正在修订草稿..."):
                run_graph_until_interrupt(resume_value=feedback)
            st.rerun()


def render_global_review_stage() -> None:
    """渲染终审界面。"""
    interrupt_data = st.session_state.interrupt_data
    if not interrupt_data:
        st.error("未检测到终审数据，请重新开始。")
        return

    full_proposal = interrupt_data.get("full_proposal", st.session_state.full_proposal)

    st.header("🔍 全文终审")
    st.success("所有章节已完成！请审核完整申请书。")

    # ── 全文展示 ──
    st.markdown(full_proposal)

    # ── 各章节快速预览 ──
    chapters = st.session_state.chapters
    with st.expander("📊 各章节详情", expanded=False):
        for cid, ctitle in CHAPTER_ORDER:
            chapter_data = ChapterData.from_dict(chapters.get(cid, {}))
            st.markdown(f"**{ctitle}** (v{chapter_data.version})")
            if chapter_data.approved:
                st.caption("✅ 已通过")
            st.text(chapter_data.draft[:200] + "..." if len(chapter_data.draft) > 200 else chapter_data.draft)
            st.divider()

    # ── 终审反馈 ──
    st.divider()
    st.subheader("💬 终审反馈")

    feedback = st.text_area(
        "终审修改意见",
        placeholder="如果满意请输入「通过」，"
        "如需修改请说明具体意见，例如：「修改第3章：科学问题的论述需要更深入」",
        height=100,
    )

    col1, col2 = st.columns(2)

    with col1:
        if st.button("✅ 通过终审", type="primary"):
            with st.spinner("正在完成终审..."):
                run_graph_until_interrupt(resume_value="通过")
            st.rerun()

    with col2:
        if st.button("🔄 提交终审修改意见", disabled=not feedback):
            with st.spinner("正在处理修改意见..."):
                run_graph_until_interrupt(resume_value=feedback)
            st.rerun()


def render_export_stage() -> None:
    """渲染导出界面。"""
    st.header("📥 导出申请书")
    st.success("申请书已通过终审，可以导出！")

    full_proposal = st.session_state.full_proposal

    # ── Markdown 下载 ──
    st.download_button(
        label="📄 下载 Markdown 文件",
        data=full_proposal,
        file_name="基金申请书.md",
        mime="text/markdown",
    )

    # ── Word 下载 ──
    try:
        from src.utils.formatter import export_to_word
        word_data = export_to_word(full_proposal)
        st.download_button(
            label="📝 下载 Word 文件",
            data=word_data,
            file_name="基金申请书.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    except ImportError:
        st.info("Word 导出需要 python-docx 库，请安装后使用。")
    except Exception as e:
        st.warning(f"Word 导出失败: {e}")

    # ── 在线预览 ──
    with st.expander("📖 在线预览", expanded=True):
        st.markdown(full_proposal)


# ═══════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════

def render_sidebar_info() -> None:
    """侧边栏 — 系统信息和流程说明。"""
    with st.sidebar:
        st.title("🧾 基金申请书助手")
        st.markdown("---")

        stage = st.session_state.stage
        stage_labels = {
            "input": "1️⃣ 输入研究描述",
            "chapter_review": "3️⃣ 章节审核",
            "global_review": "4️⃣ 全文终审",
            "export": "5️⃣ 导出",
        }
        current_label = stage_labels.get(stage, stage)
        st.markdown(f"**当前阶段**: {current_label}")

        st.markdown("---")
        st.markdown("### 流程说明")
        steps = [
            "1. 输入研究描述",
            "2. 系统自动解析主题和检索文献",
            "3. 逐章节生成-审核循环",
            "4. 全文终审",
            "5. 导出申请书",
        ]
        for step in steps:
            st.markdown(step)

        # 重置按钮
        st.markdown("---")
        if st.button("🔄 重新开始"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()


# ═══════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════

def main() -> None:
    """Streamlit 主入口。"""
    st.set_page_config(
        page_title="基金申请书撰写助手",
        page_icon="🧾",
        layout="wide",
    )

    init_session_state()
    render_sidebar_info()

    stage = st.session_state.stage

    if stage == "input":
        render_input_stage()
    elif stage == "chapter_review":
        # 如果刚完成文献检索，先展示一下论文
        if st.session_state.papers and len(st.session_state.completed_chapters) == 0:
            render_papers_stage()
            st.divider()
        render_chapter_review_stage()
    elif stage == "global_review":
        render_global_review_stage()
    elif stage == "export":
        render_export_stage()
    else:
        st.error(f"未知的阶段: {stage}")
        if st.button("重新开始"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()


if __name__ == "__main__":
    main()