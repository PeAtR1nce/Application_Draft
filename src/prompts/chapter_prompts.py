"""章节 Prompt 模板。

为 8 个章节分别定义生成 prompt 模板。
每个模板接收：研究主题、关键词、已写章节摘要、用户反馈（修订时）。
"""

from src.config.settings import CHAPTER_ORDER

# 章节编号 -> prompt 模板
CHAPTER_PROMPTS: dict[str, str] = {}

# ── 一、立项依据 ──
CHAPTER_PROMPTS["1"] = """你是一位经验丰富的基金申请书撰写专家。请根据以下信息撰写「{chapter_title}」章节。

【研究主题】
{research_topic}

【关键词】
{keywords}

【撰写要求】
1. **必须围绕上述研究主题和关键词撰写具体内容，不要使用 [研究主题]、[核心应用场景]、[关键科学问题] 等占位符**
2. 论述本项目的立项依据，包括研究背景、国内外研究现状分析
3. 阐述该研究的必要性和紧迫性
4. 内容要具体、有深度，体现对该领域的深入了解
5. 不要生成不存在的文献引用编号（如 [1]、[2]）
6. 语言要学术、严谨、有说服力
7. 篇幅适中，结构清晰，分段落论述

请直接输出正文内容，不要添加额外的标题或前言。"""

# ── 二、1、研究目标 ──
CHAPTER_PROMPTS["2"] = """你是一位经验丰富的基金申请书撰写专家。请根据以下信息撰写「{chapter_title}」章节。

【研究主题】
{research_topic}

【关键词】
{keywords}

【撰写要求】
1. **必须围绕上述研究主题和关键词撰写具体内容，不要使用占位符**
2. 明确阐述本项目的总体目标和具体目标
3. 目标要具体、可衡量、与研究主题紧密相关
4. 分条列出具体目标（3-5条）
5. 语言简洁、精准
6. 不要生成不存在的文献引用编号

请直接输出正文内容。"""

# ── 二、2、拟解决的关键科学问题 ──
CHAPTER_PROMPTS["3"] = """你是一位经验丰富的基金申请书撰写专家。请根据以下信息撰写「{chapter_title}」章节。

【研究主题】
{research_topic}

【关键词】
{keywords}

【撰写要求】
1. **必须围绕上述研究主题和关键词撰写具体内容，不要使用占位符**
2. 提炼本项目拟解决的关键科学问题（1-3个）
3. 每个科学问题需要说明其为什么是"关键的"、"科学的"
4. 分析该问题的难点和解决该问题的意义
5. 语言要准确、深入
6. 不要生成不存在的文献引用编号

请直接输出正文内容。"""

# ── 二、3、研究内容 ──
CHAPTER_PROMPTS["4"] = """你是一位经验丰富的基金申请书撰写专家。请根据以下信息撰写「{chapter_title}」章节。

【研究主题】
{research_topic}

【关键词】
{keywords}

【已写章节摘要】
{chapter_summaries}

【撰写要求】
1. **必须围绕上述研究主题和关键词撰写具体内容，不要使用占位符**
2. 详细阐述本项目的研究内容（3-5个研究内容）
3. 每个研究内容需要说明研究什么、为什么重要
4. 研究内容之间要有逻辑关联，形成体系
5. 与前面已写的章节保持一致性
6. 不要生成不存在的文献引用编号

请直接输出正文内容。"""

# ── 二、4、技术路线 ──
CHAPTER_PROMPTS["5"] = """你是一位经验丰富的基金申请书撰写专家。请根据以下信息撰写「{chapter_title}」章节。

【研究主题】
{research_topic}

【关键词】
{keywords}

【已写章节摘要】
{chapter_summaries}

【撰写要求】
1. **必须围绕上述研究主题和关键词撰写具体内容，不要使用占位符**
2. 描述本项目的技术路线和研究方法
3. 说明采用这些方法的理由
4. 用文字描述技术路线图（可以用→表示流程）
5. 说明关键技术手段和可行性
6. 与前面的研究内容相呼应
7. 不要生成不存在的文献引用编号

请直接输出正文内容。"""

# ── 二、5、特色与创新点 ──
CHAPTER_PROMPTS["6"] = """你是一位经验丰富的基金申请书撰写专家。请根据以下信息撰写「{chapter_title}」章节。

【研究主题】
{research_topic}

【关键词】
{keywords}

【已写章节摘要】
{chapter_summaries}

【撰写要求】
1. **必须围绕上述研究主题和关键词撰写具体内容，不要使用占位符**
2. 凝练本项目的特色与创新点（2-4个）
3. 每个创新点需要说明"新"在哪里，与现有研究的区别
4. 创新可以是理论创新、方法创新或应用创新
5. 论述要有说服力，体现项目的学术价值
6. 不要生成不存在的文献引用编号

请直接输出正文内容。"""

# ── 二、6、年度研究计划及预期成果 ──
CHAPTER_PROMPTS["7"] = """你是一位经验丰富的基金申请书撰写专家。请根据以下信息撰写「{chapter_title}」章节。

【研究主题】
{research_topic}

【关键词】
{keywords}

【撰写要求】
1. **必须围绕上述研究主题和关键词撰写具体内容，不要使用占位符**
2. 按年度（一般3-4年）列出研究计划
3. 每个年度说明具体的研究任务和阶段性目标
4. 列出预期成果（论文、专利、软件著作权等）
5. 计划要合理可行，任务分配要具体
6. 不要生成不存在的文献引用编号

请直接输出正文内容。"""

# ── 三、研究基础 ──
CHAPTER_PROMPTS["8"] = """你是一位经验丰富的基金申请书撰写专家。请根据以下信息撰写「{chapter_title}」章节。

【研究主题】
{research_topic}

【关键词】
{keywords}

【撰写要求】
1. **必须围绕上述研究主题和关键词撰写具体内容，不要使用占位符**
2. 描述与本项目相关的前期研究基础
3. 说明申请者及团队的研究能力和相关成果
4. 说明已有的实验条件和研究平台
5. 语气客观，实事求是
6. 由于这是模板生成，请生成通用的、可替换的占位描述
7. 不要生成不存在的文献引用编号

请直接输出正文内容。"""


def get_chapter_prompt(chapter_id: str, **kwargs: str) -> str:
    """获取指定章节的 prompt 并填充变量。

    Args:
        chapter_id: 章节编号（"1"-"8"）
        **kwargs: 模板变量（research_topic, keywords,
                  chapter_summaries, user_feedback 等）

    Returns:
        填充好的 prompt 字符串
    """
    # 查找章节标题
    chapter_title = ""
    for cid, title in CHAPTER_ORDER:
        if cid == chapter_id:
            chapter_title = title
            break

    template = CHAPTER_PROMPTS.get(chapter_id, "")
    if not template:
        raise ValueError(f"未找到章节 {chapter_id} 的 prompt 模板")

    # 如果模板中有 {chapter_title} 但没有传入，自动填充
    if "{chapter_title}" in template and "chapter_title" not in kwargs:
        kwargs["chapter_title"] = chapter_title

    # 如果没有传入 keywords，用空字符串
    for key in ["research_topic", "keywords", "chapter_summaries"]:
        if key not in kwargs:
            kwargs[key] = ""

    return template.format(**kwargs)
