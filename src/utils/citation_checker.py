"""引用完整性校验模块。

检查申请书中的文献引用是否完整：
- 所有 [编号] 引用是否有对应的参考文献条目
- 参考文献列表是否有被引用的条目缺失
"""

import re


def check_citations(text: str, reference_count: int) -> dict[str, list[int]]:
    """校验文本中的引用完整性。

    Args:
        text: 申请书全文
        reference_count: 参考文献的总数量

    Returns:
        {
            "cited_numbers": [1, 3, 5],       # 正文中引用的编号
            "missing_references": [2, 4],      # 引用了但参考文献中缺失的编号
            "uncited_references": [6, 7, 8],   # 参考文献中有但正文中未引用的编号
        }
    """
    # 提取正文中所有 [编号] 引用
    cited_numbers = sorted(set(
        int(match) for match in re.findall(r"\[(\d+)\]", text)
    ))

    # 有效的参考文献编号范围
    valid_range = set(range(1, reference_count + 1))

    # 引用了但参考文献中缺失
    missing = sorted(set(cited_numbers) - valid_range)

    # 参考文献中有但未被引用
    uncited = sorted(valid_range - set(cited_numbers))

    return {
        "cited_numbers": cited_numbers,
        "missing_references": missing,
        "uncited_references": uncited,
    }


def format_citation_report(report: dict[str, list[int]]) -> str:
    """格式化引用校验报告。

    Args:
        report: check_citations 返回的校验结果

    Returns:
        格式化的报告文本
    """
    lines = ["📋 引用完整性校验报告"]

    cited = report["cited_numbers"]
    missing = report["missing_references"]
    uncited = report["uncited_references"]

    if cited:
        lines.append(f"✅ 已引用的编号: {cited}")

    if missing:
        lines.append(f"❌ 引用了但参考文献缺失的编号: {missing}")

    if uncited:
        lines.append(f"⚠️ 参考文献中未被引用的编号: {uncited}")

    if not missing and not uncited:
        lines.append("🎉 所有引用完整，无问题！")

    return "\n".join(lines)