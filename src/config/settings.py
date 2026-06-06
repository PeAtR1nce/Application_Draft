"""全局配置模块。

集中管理 API 密钥、模型名称、章节顺序、论文数量等常量，
避免在代码中散落魔法值。
"""

# ===== LLM 配置 =====
# DashScope OpenAI 兼容 API 端点
LLM_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
# 请替换为您的 DashScope API Key
LLM_API_KEY = "API_KEY"
# 模型名称
LLM_MODEL = "qwen3.6-plus"
# 生成温度（创造性写作稍高，结构化内容偏低）
LLM_TEMPERATURE = 0.7
# 最大输出 token 数
LLM_MAX_TOKENS = 4096

# ===== 检索配置 =====
# Semantic Scholar API 端点
SEMANTIC_SCHOLAR_API_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
# 检索论文数量
PAPER_COUNT = 10

# ===== 章节定义 =====
# 章节编号 -> (编号, 标题) 有序映射
CHAPTER_ORDER = [
    ("1", "一、立项依据"),
    ("2", "二、1、研究目标"),
    ("3", "二、2、拟解决的关键科学问题"),
    ("4", "二、3、研究内容"),
    ("5", "二、4、技术路线"),
    ("6", "二、5、特色与创新点"),
    ("7", "二、6、年度研究计划及预期成果"),
    ("8", "三、研究基础"),
]

# ===== 流程控制 =====
# 对话历史压缩阈值（超过此条数则压缩为摘要）
CONVERSATION_COMPACT_THRESHOLD = 5
# 已写章节摘要的最大字数
CHAPTER_SUMMARY_MAX_CHARS = 200
