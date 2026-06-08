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
import sys
from pathlib import Path
root_dir = Path(__file__).parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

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
        "chapters": {},         # 章节完成数据
        "full_proposal": "",    # 完整申请书
        "completed_chapters": [],  # 已完成的章节编号列表
        "review_mode": "full",     # "single" = 单章审核, "full" = 全文预览
        "chapter_to_revise": None, # 用户选择要修改的章节编号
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
        "然后逐章节生成申请书内容。"
    )

    user_input = st.text_area(
        "研究描述",
        placeholder="例如：我想申请一个关于深度学习在医学影像诊断中应用的国家自然科学基金项目，"
        "重点关注肺部CT图像的自动病灶检测与分类...",
        height=200,
    )

    if st.button("🚀 开始生成", type="primary", disabled=not user_input):
        st.session_state.user_input = user_input
        with st.spinner("正在解析研究主题..."):
            run_graph_until_interrupt(
                input_data={"user_input": user_input, "chapters": {}}
            )
        st.rerun()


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

    # ── 历史版本查看 ──
    _render_version_history(chapter_id)

    # ── 基本信息（侧边栏） ──
    with st.sidebar:
        st.subheader("📋 基本信息")
        st.markdown(f"**研究主题**: {st.session_state.research_topic}")
        st.markdown(f"**关键词**: {', '.join(st.session_state.keywords)}")

    # ── 反馈输入 ──
    st.divider()
    st.subheader("💬 审核反馈")

    # 使用 chapter_id + version 作为 key，版本更新时 text_area 自动重置
    feedback_key = f"feedback_{chapter_id}_{version}"
    feedback = st.text_area(
        "修改意见",
        placeholder="如果满意请输入「通过」，"
        "如需修改请输入具体修改意见，例如：「第三段的论述不够充分，请补充实验数据支撑」",
        height=100,
        key=feedback_key,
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

    # ── 时间旅行面板 ──
    st.divider()
    _render_time_travel_panel()


def render_global_review_stage() -> None:
    """渲染终审/全文预览界面。

    支持两种模式：
    - review_mode="full"：全文预览，展示所有章节及历史草稿，支持退回到特定章节修改
    - review_mode="single"：单章审核模式（从全文预览跳回某章修改）
    """
    mode = st.session_state.review_mode

    if mode == "single":
        _render_chapter_review_mode()
        return

    _render_full_preview_mode()


def _try_terminate_and_export() -> None:
    """尝试通过终审。

    如果图有中断（如 global_review interrupt），通过图恢复。
    如果图已经到达 END（用户已从预览修改过章节），直接将图状态标记为已终审通过。
    """
    graph = st.session_state.get("graph")
    config = st.session_state.get("config")
    if graph is None or config is None:
        st.session_state.stage = "export"
        return

    try:
        # 检查是否有中断
        interrupt_data = check_interrupt(graph, config)
        if interrupt_data:
            # 有中断，通过图恢复
            run_graph_until_interrupt(resume_value="通过")
        else:
            # 图已到达 END，直接标记
            st.session_state.stage = "export"
    except Exception:
        # 图执行失败，降级为直接导出
        st.session_state.stage = "export"


def _try_handle_global_review(feedback: str) -> None:
    """尝试处理终审反馈。

    如果图有中断，通过图处理。
    如果图已到达 END，降级为提示用户先通过终审。
    """
    graph = st.session_state.get("graph")
    config = st.session_state.get("config")
    if graph is None or config is None:
        st.error("图实例未初始化，请重新开始。")
        return

    try:
        interrupt_data = check_interrupt(graph, config)
        if interrupt_data:
            run_graph_until_interrupt(resume_value=feedback)
        else:
            # 图已到达 END，无法通过图处理
            st.info("当前图已到达终态，无法处理全局修改意见。请先导出，或通过各章节的「修改此章节」按钮修改单个章节。")
    except Exception:
        st.error("处理全局反馈失败。请尝试使用各章节的「修改此章节」按钮。")


def _render_full_preview_mode() -> None:
    """渲染全文预览模式 — 展示所有章节最终稿及历史草稿。"""
    interrupt_data = st.session_state.interrupt_data

    full_proposal = ""
    if interrupt_data:
        full_proposal = interrupt_data.get("full_proposal", "")
    if not full_proposal:
        full_proposal = st.session_state.full_proposal

    st.header("📄 全文预览")
    if full_proposal:
        st.success("所有章节已完成！可在下方查看各章节详情或下载全文。")
    else:
        st.info("正在生成全文预览...")

    # ── 切换按钮 ──
    if full_proposal:
        show_full = st.session_state.get("preview_show_full", False)
        if show_full:
            with st.expander("📄 完整申请书全文", expanded=True):
                st.markdown(full_proposal)
            if st.button("🔍 返回章节详情", use_container_width=True):
                st.session_state.preview_show_full = False
                st.rerun()
        else:
            if st.button("📄 查看完整申请书全文", type="primary", use_container_width=True):
                st.session_state.preview_show_full = True
                st.rerun()

    # ── 各章节详情（含历史草稿） ──
    chapters = st.session_state.chapters

    st.divider()
    st.subheader("📑 各章节详情及历史版本")

    for cid, ctitle in CHAPTER_ORDER:
        if cid not in chapters:
            with st.expander(f"❌ {ctitle}（未生成）", disabled=True):
                st.caption("此章节尚未生成")
            continue

        chapter_data = ChapterData.from_dict(chapters[cid])

        # 判断章节状态
        status_icon = "✅" if chapter_data.approved else "📝"
        version_info = f"第 {chapter_data.version} 版"

        with st.expander(f"{status_icon} {ctitle}（{version_info}）", expanded=cid == st.session_state.get("highlight_chapter")):
            # 最终稿
            st.markdown("**📝 最终稿：**")
            st.markdown(chapter_data.draft)
            st.caption(f"版本：{version_info} | 状态：{'已通过' if chapter_data.approved else '审核中'}")

            # 历史草稿
            draft_history = chapter_data.draft_history
            if len(draft_history) > 0:
                st.divider()
                st.markdown(f"**📜 历史草稿（{len(draft_history)} 个版本）**")
                for h in draft_history:
                    h_version = h.get("version", "?")
                    h_draft = h.get("draft", "")
                    with st.expander(f"📄 第 {h_version} 版", expanded=False):
                        st.markdown(h_draft)

            # 修改按钮
            st.divider()
            col_edit, _ = st.columns([1, 3])
            with col_edit:
                if st.button(f"✏️ 修改此章节", key=f"edit_chapter_{cid}", use_container_width=True):
                    _jump_to_chapter_for_edit(cid)

    # ── 时间旅行面板 ──
    st.divider()
    _render_time_travel_panel()

    # ── 终审操作 ──
    st.divider()
    st.subheader("💬 终审")

    feedback = st.text_area(
        "终审修改意见（全局）",
        placeholder="如果满意请输入「通过」，\n如需修改请说明具体意见，例如：「修改第3章：科学问题的论述需要更深入」",
        height=100,
    )

    col1, col2 = st.columns(2)

    with col1:
        if st.button("✅ 通过终审", type="primary", use_container_width=True):
            with st.spinner("正在完成终审..."):
                _try_terminate_and_export()
            st.rerun()

    with col2:
        if st.button("🔄 提交终审修改意见", disabled=not feedback, use_container_width=True):
            with st.spinner("正在处理修改意见..."):
                _try_handle_global_review(feedback)
            st.rerun()


def _render_chapter_review_mode() -> None:
    """单章审核模式 — 从全文预览退回到特定章节修改。

    此模式不调用图的 interrupt，而是直接在 Streamlit 中调用 LLM 修订。
    """
    chapter_to_revise = st.session_state.get("chapter_to_revise")
    if not chapter_to_revise:
        st.error("未指定要修改的章节，请返回全文预览选择。")
        if st.button("🔙 返回全文预览"):
            st.session_state.review_mode = "full"
            st.rerun()
        return

    chapters = st.session_state.chapters
    if chapter_to_revise not in chapters:
        st.error(f"章节 {chapter_to_revise} 尚未生成，请返回全文预览。")
        if st.button("🔙 返回全文预览"):
            st.session_state.review_mode = "full"
            st.rerun()
        return

    chapter_data = ChapterData.from_dict(chapters.get(chapter_to_revise, {}))

    # 查找章节标题
    chapter_title = "未知章节"
    for cid, title in CHAPTER_ORDER:
        if cid == chapter_to_revise:
            chapter_title = title
            break

    st.header(f"✏️ 修改：{chapter_title}")
    st.caption(f"当前版本：第 {chapter_data.version} 版")

    # 显示当前章节内容
    with st.expander("📖 当前章节内容", expanded=True):
        st.markdown(chapter_data.draft)

    # 显示历史草稿
    if chapter_data.draft_history:
        with st.expander("📜 历史草稿", expanded=False):
            for h in chapter_data.draft_history:
                h_version = h.get("version", "?")
                h_draft = h.get("draft", "")
                st.markdown(f"**第 {h_version} 版：**")
                st.markdown(h_draft)
                st.divider()

    # 修改意见输入
    st.divider()
    feedback = st.text_area(
        "修改意见",
        placeholder="请输入具体修改意见，例如：「第三段的论述不够充分，请补充实验数据支撑」",
        height=100,
        key="edit_chapter_feedback",
    )

    col1, col2 = st.columns(2)

    with col1:
        if st.button("💾 保存修改并返回预览", type="primary", disabled=not feedback):
            with st.spinner("正在修订章节..."):
                _revise_chapter_direct(chapter_to_revise, feedback)
            st.session_state.review_mode = "full"
            st.session_state.highlight_chapter = chapter_to_revise
            st.success("修改已保存！")
            st.rerun()

    with col2:
        if st.button("🔙 取消修改，返回预览"):
            st.session_state.review_mode = "full"
            st.rerun()


def _jump_to_chapter_for_edit(chapter_id: str) -> None:
    """跳转到指定章节的修改模式。"""
    st.session_state.review_mode = "single"
    st.session_state.chapter_to_revise = chapter_id
    st.rerun()


def _revise_chapter_direct(chapter_id: str, feedback: str) -> None:
    """直接在 Streamlit 中调用 LLM 修订章节（不经过图的 interrupt）。

    流程：
    1. 从 session_state 读取当前章节数据
    2. 调用 LLM 进行修订
    3. 将旧版本存入 draft_history
    4. 更新章节数据并写回 session_state
    """
    from src.config.settings import LLM_MODEL
    from src.llm.client import get_llm
    from src.prompts.system_prompts import REVISION_SYSTEM

    chapters = st.session_state.chapters
    chapter_data = ChapterData.from_dict(chapters.get(chapter_id, {}))

    # 组装修订 prompt
    revision_prompt = (
        f"【当前草稿（第 {chapter_data.version} 版）】\n\n"
        f"{chapter_data.draft}\n\n"
        f"【修改意见】\n{feedback}\n\n"
        f"请根据修改意见修订上文。"
    )

    try:
        llm = get_llm(model=LLM_MODEL, temperature=0.7)
        response = llm.invoke([
            {"role": "system", "content": REVISION_SYSTEM},
            {"role": "user", "content": revision_prompt},
        ])
        revised_draft = response.content.strip()
    except Exception as e:
        st.error(f"修订失败: {e}")
        return

    # 将当前草稿存档到历史
    chapter_data.draft_history.append({
        "version": chapter_data.version,
        "draft": chapter_data.draft,
    })

    # 更新章节数据
    chapter_data.draft = revised_draft
    chapter_data.version += 1
    chapter_data.conversation_history.extend([
        {"role": "user", "content": feedback},
        {"role": "assistant", "content": revised_draft},
    ])

    # 写回 session_state
    chapters[chapter_id] = chapter_data.to_dict()
    st.session_state.chapters = chapters

    # 同步回图的检查点（确保图状态与 session_state 一致）
    _sync_chapters_to_graph(chapter_id, chapter_data.to_dict())

    # 重新生成 full_proposal
    _regenerate_full_proposal()


def _sync_chapters_to_graph(
    chapter_id: str, chapter_data: dict,
) -> None:
    """将修改后的章节数据同步到图的检查点状态。

    确保后续图操作（如终审通过、再次修改等）能看到最新的章节数据。
    """
    graph = st.session_state.get("graph")
    config = st.session_state.get("config")
    if graph is None or config is None:
        return

    try:
        # 获取当前图的最新状态
        current = graph.get_state(config)
        current_chapters = current.values.get("chapters", {})
        if not isinstance(current_chapters, dict):
            current_chapters = {}

        # 合并更新
        updated_chapters = dict(current_chapters)
        updated_chapters[chapter_id] = chapter_data

        # 写回图状态
        graph.update_state(
            config,
            {"chapters": updated_chapters},
        )
    except Exception:
        # 同步失败不影响用户体验，静默忽略
        pass


def _regenerate_full_proposal() -> None:
    """根据当前 chapters 状态重新生成完整申请书。"""
    chapters = st.session_state.chapters
    research_topic = st.session_state.research_topic

    parts = []
    parts.append("# 国家自然科学基金申请书\n\n")
    parts.append(f"**研究主题**: {research_topic}\n\n")
    parts.append("---\n\n")

    for chapter_id, chapter_title in CHAPTER_ORDER:
        chapter_data = ChapterData.from_dict(chapters.get(chapter_id, {}))
        parts.append(f"## {chapter_title}\n\n")
        parts.append(f"{chapter_data.draft}\n\n")
        parts.append("---\n\n")

    full_proposal = "".join(parts)
    st.session_state.full_proposal = full_proposal


def _render_time_travel_panel() -> None:
    """渲染时间旅行面板 — 列出所有历史检查点，允许恢复到任意状态。"""
    graph = st.session_state.get("graph")
    config = st.session_state.get("config")

    if graph is None or config is None:
        return

    with st.expander("🕐 时间旅行 — 恢复到任意历史检查点"):
        try:
            history = list(graph.get_state_history(config))
        except Exception as e:
            st.warning(f"无法获取检查点历史: {e}")
            return

        if len(history) <= 1:
            st.info("暂无历史检查点。完成章节审核后，检查点将自动保存。")
            return

        st.caption(f"共 {len(history)} 个检查点（最新状态在最下方）")

        # 获取当前检查点 ID，用于标记
        current_snapshot = graph.get_state(config)
        current_cp_id = current_snapshot.config.get("configurable", {}).get("checkpoint_id")

        # 反转列表，让最新的在最上面
        for i, snapshot in enumerate(reversed(history)):
            cp_id = snapshot.config.get("configurable", {}).get("checkpoint_id", "")
            next_nodes = list(snapshot.next)
            values = snapshot.values

            # 构建检查点描述
            node_info = ", ".join(next_nodes) if next_nodes else "（已完成）"
            completed = values.get("completed_chapters", [])
            chapters_data = values.get("chapters", {})

            # 检查是否有中断
            has_interrupt = False
            interrupt_info = ""
            for task in snapshot.tasks:
                if task.interrupts:
                    has_interrupt = True
                    payload = task.interrupts[0].value
                    if payload.get("type") == "chapter_review":
                        interrupt_info = f"审核: {payload.get('chapter_title', '未知章节')}"
                    elif payload.get("type") == "global_review":
                        interrupt_info = "全文终审"

            # 渲染检查点卡片
            is_current = cp_id == current_cp_id
            border_color = "🟢" if is_current else "⚪"

            st.markdown(f"**{border_color} 检查点 #{len(history) - i}**")

            # 状态信息
            col1, col2, col3 = st.columns(3)
            with col1:
                st.caption(f"**节点**: `{node_info}`")
            with col2:
                st.caption(f"**已完成章节**: {len(completed)}/{len(CHAPTER_ORDER)}")
            with col3:
                if interrupt_info:
                    st.caption(f"**中断**: {interrupt_info}")

            # 章节版本概览
            if chapters_data:
                version_summary = []
                for cid, ctitle in CHAPTER_ORDER:
                    if cid in chapters_data:
                        ch = ChapterData.from_dict(chapters_data[cid])
                        if ch.draft:
                            status = "✅" if ch.approved else "📝"
                            version_summary.append(f"{ctitle[:4]}:v{ch.version}{status}")
                if version_summary:
                    st.caption(f"**章节状态**: {' | '.join(version_summary)}")

            # 恢复按钮
            if is_current:
                st.info("📍 当前状态")
            else:
                if st.button(
                    "🔀 恢复到此检查点",
                    key=f"restore_{cp_id}",
                    use_container_width=True,
                ):
                    _restore_checkpoint(snapshot.config)
                    st.rerun()

            st.divider()


def _restore_checkpoint(target_config: dict) -> None:
    """恢复到指定的检查点。

    通过 invoke(None, target_config) 让图从目标检查点继续执行，
    直到遇到下一个中断或完成。

    Args:
        target_config: 目标检查点的 config，包含 checkpoint_id
    """
    graph = get_or_create_graph()
    config = create_config()

    try:
        # 从目标检查点继续执行
        # invoke(None, config) 表示不传入新输入，从检查点继续
        graph.invoke(None, target_config)

        # 同步图状态到 session_state
        update_state_from_snapshot(graph, config)

        # 检查恢复后的中断状态
        interrupt_data = check_interrupt(graph, config)
        if interrupt_data:
            st.session_state.interrupt_data = interrupt_data
            interrupt_type = interrupt_data.get("type", "")
            if interrupt_type == "chapter_review":
                st.session_state.stage = "chapter_review"
                st.success(f"已恢复到章节审核中断点，当前章节: {interrupt_data.get('chapter_title', '未知')}")
            elif interrupt_type == "global_review":
                st.session_state.stage = "global_review"
                st.success("已恢复到全文终审中断点")
        else:
            # 无中断，检查是否完成
            snapshot = graph.get_state(config)
            values = snapshot.values
            if values.get("global_review_approved"):
                st.session_state.stage = "export"
                st.success("已恢复到导出阶段")
            elif not snapshot.next:
                # 图已到达 END
                st.session_state.stage = "global_review"
                st.info("已恢复到一个完成状态，请继续操作")
            else:
                # 还有未完成的节点
                st.session_state.stage = "chapter_review"
                st.info("已恢复，继续处理...")

    except Exception as e:
        st.error(f"恢复检查点失败: {e}")


def render_export_stage() -> None:
    """渲染导出界面。"""
    st.header("📥 导出申请书")
    st.success("申请书已通过终审，可以导出！")

    full_proposal = st.session_state.full_proposal

    # ── 在线预览（增强版，与全文预览一致） ──
    with st.expander("📖 在线预览（所有章节及历史草稿）", expanded=True):
        _render_full_preview_embedded()

    # ── Markdown 下载 ──
    st.divider()
    st.subheader("📦 导出文件")
    st.download_button(
        label="📄 下载 Markdown 文件",
        data=full_proposal,
        file_name="基金申请书.md",
        mime="text/markdown",
        use_container_width=True,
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
            use_container_width=True,
        )
    except ImportError:
        st.info("Word 导出需要 python-docx 库，请安装后使用。")
    except Exception as e:
        st.warning(f"Word 导出失败: {e}")

    # ── 时间旅行面板 ──
    st.divider()
    _render_time_travel_panel()


def _render_full_preview_embedded() -> None:
    """内嵌的全文预览组件（在导出阶段使用，只读模式）。"""
    chapters = st.session_state.chapters

    for cid, ctitle in CHAPTER_ORDER:
        if cid not in chapters:
            with st.expander(f"❌ {ctitle}（未生成）", disabled=True):
                st.caption("此章节尚未生成")
            continue

        chapter_data = ChapterData.from_dict(chapters[cid])
        status_icon = "✅" if chapter_data.approved else "📝"
        version_info = f"第 {chapter_data.version} 版"

        with st.expander(f"{status_icon} {ctitle}（{version_info}）"):
            st.markdown("**最终稿：**")
            st.markdown(chapter_data.draft)
            st.caption(f"版本：{version_info} | 状态：{'已通过' if chapter_data.approved else '审核中'}")

            # 历史草稿
            draft_history = chapter_data.draft_history
            if len(draft_history) > 0:
                st.divider()
                st.markdown(f"**📜 历史草稿（{len(draft_history)} 个版本）**")
                for h in draft_history:
                    h_version = h.get("version", "?")
                    h_draft = h.get("draft", "")
                    with st.expander(f"📄 第 {h_version} 版", expanded=False):
                        st.markdown(h_draft)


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
            "global_review": "4️⃣ 全文终审" if st.session_state.get("review_mode") == "full" else "4️⃣ 修改章节",
            "export": "5️⃣ 导出",
        }
        current_label = stage_labels.get(stage, stage)
        st.markdown(f"**当前阶段**: {current_label}")

        st.markdown("---")
        st.markdown("### 流程说明")
        steps = [
            "1. 输入研究描述",
            "2. 系统自动解析主题和关键词",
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
# 历史版本查看
# ═══════════════════════════════════════════

def _render_version_history(chapter_id: str) -> None:
    """在章节审核界面渲染历史版本查看器。

    从 chapters 状态中读取 draft_history，展示为下拉选择器，
    用户可切换查看任意历史版本的内容。
    """
    chapters = st.session_state.chapters
    chapter_data = ChapterData.from_dict(chapters.get(chapter_id, {}))
    draft_history = chapter_data.draft_history

    if len(draft_history) <= 1:
        return

    with st.expander("📜 历史版本查看", expanded=False):
        history_versions = [h for h in draft_history]
        version_labels = {
            h["version"]: f"📄 第 {h['version']} 版"
            for h in history_versions
        }
        sorted_versions = sorted(version_labels.keys(), reverse=True)
        sorted_labels = [version_labels[v] for v in sorted_versions]

        selected_label = st.selectbox(
            "选择历史版本",
            sorted_labels,
            key=f"version_selector_{chapter_id}",
        )
        selected_version = int(selected_label.replace("📄 第 ", "").replace(" 版", ""))

        for h in history_versions:
            if h["version"] == selected_version:
                st.divider()
                st.caption(f"📄 第 {selected_version} 版草稿")
                st.markdown(h["draft"])
                break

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