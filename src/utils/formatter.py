"""文档格式化与导出模块。

提供 Markdown 文本拼装和 Word 文件导出功能。
"""

import io

from docx import Document
from docx.shared import Pt


def export_to_word(markdown_text: str) -> bytes:
    """将 Markdown 格式的申请书导出为 Word 文件。

    Args:
        markdown_text: Markdown 格式的完整申请书文本

    Returns:
        Word 文件的二进制数据
    """
    doc = Document()

    # 设置默认字体
    style = doc.styles["Normal"]
    font = style.font
    font.name = "宋体"
    font.size = Pt(12)

    # 按行解析 Markdown 并转换为 Word 元素
    lines = markdown_text.split("\n")
    for line in lines:
        stripped = line.strip()

        if stripped.startswith("# ") and not stripped.startswith("## "):
            # 一级标题
            heading = doc.add_heading(stripped[2:], level=1)
        elif stripped.startswith("## "):
            # 二级标题
            heading = doc.add_heading(stripped[3:], level=2)
        elif stripped.startswith("---"):
            # 分隔线 → 空行
            doc.add_paragraph("")
        elif stripped.startswith("**") and stripped.endswith("**"):
            # 加粗段落
            para = doc.add_paragraph()
            run = para.add_run(stripped[2:-2])
            run.bold = True
        elif stripped == "":
            # 空行
            continue
        else:
            # 普通段落
            doc.add_paragraph(stripped)

    # 导出到字节流
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)

    return buffer.read()