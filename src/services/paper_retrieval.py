"""文献检索服务。

调用 Semantic Scholar API 检索相关论文，并将结果格式化为引用字符串，
供后续章节生成时引用。包含重试机制和错误处理。
"""

import time

import requests

from src.config.settings import PAPER_COUNT, SEMANTIC_SCHOLAR_API_URL


# 重试配置
_MAX_RETRIES = 3
_RETRY_DELAY_SECONDS = 2


def search_papers(
    keywords: list[str],
    limit: int = PAPER_COUNT,
) -> list[dict[str, str]]:
    """根据关键词检索 Semantic Scholar 论文。

    包含重试机制：请求失败时最多重试 3 次，每次间隔 2 秒。

    Args:
        keywords: 关键词列表
        limit: 检索数量上限

    Returns:
        论文列表，每篇包含 title, authors, year, abstract, url
    """
    query = " ".join(keywords)
    fields = "title,authors,year,abstract,url,tldr"
    params = {
        "query": query,
        "limit": limit,
        "fields": fields,
    }

    for attempt in range(_MAX_RETRIES):
        try:
            response = requests.get(
                SEMANTIC_SCHOLAR_API_URL,
                params=params,
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()
            break
        except requests.RequestException as e:
            if attempt < _MAX_RETRIES - 1:
                print(f"[文献检索] 第 {attempt + 1} 次请求失败，正在重试: {e}")
                time.sleep(_RETRY_DELAY_SECONDS)
            else:
                print(f"[文献检索] 所有重试均失败: {e}")
                return []

    papers = []
    for item in data.get("data", []):
        authors = item.get("authors", [])
        author_names = ", ".join(
            [a.get("name", "") for a in authors[:3]]
        ) if authors else "未知作者"

        papers.append({
            "title": item.get("title", "") or "未知标题",
            "authors": author_names,
            "year": item.get("year") or "未知年份",
            "abstract": item.get("abstract", "") or "",
            "url": item.get("url", "") or "",
            "tldr": item.get("tldr", {}).get("text", "") if item.get("tldr") else "",
        })

    # 过滤掉无标题的条目
    papers = [p for p in papers if p["title"] != "未知标题"]

    print(f"[文献检索] 检索到 {len(papers)} 篇论文")
    return papers


def format_references(papers: list[dict[str, str]], max_length: int = 3000) -> str:
    """将论文列表格式化为引用字符串。

    Args:
        papers: search_papers 返回的论文列表
        max_length: 输出最大长度（防止 token 超限）

    Returns:
        格式化的引用文本，每篇论文一行，带编号
    """
    if not papers:
        return "未检索到相关文献。"

    lines = []
    for i, paper in enumerate(papers, 1):
        ref = (
            f"[{i}] {paper['authors']}. "
            f"{paper['title']}. "
            f"({paper['year']}). "
        )
        if paper.get("abstract"):
            abstract = paper["abstract"][:200]
            ref += f"摘要: {abstract}...\n"
        else:
            ref += "\n"
        if paper.get("url"):
            ref += f"   链接: {paper['url']}\n"
        lines.append(ref)

    result = "\n".join(lines)

    # Token 控制：截断过长的引用
    if len(result) > max_length:
        result = result[:max_length] + "\n...（引用过长，已截断）"

    return result