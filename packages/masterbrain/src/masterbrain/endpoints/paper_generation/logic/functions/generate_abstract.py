"""
生成Abstract摘要
"""

from pydantic import BaseModel

from masterbrain.agents import structured_output
from masterbrain.endpoints.paper_generation.logic.config import Configuration


class Abstract(BaseModel):
    """Abstract内容"""

    content: str


async def generate_abstract(
    title: str,
    introduction: str,
    methods: str,
    results: str,
    discussion: str,
    config: Configuration,
) -> Abstract:
    """
    生成摘要

    Args:
        title: 题目
        introduction: 引言
        methods: 方法
        results: 结果
        discussion: 讨论
        config: 配置

    Returns:
        摘要文本
    """
    abstract_prompt = f"""Write a concise abstract for a Nature journal research paper.

Title: {title}

Key elements to include:
- Background (introduction): {introduction}...
- Methods (brief): {methods}...
- Results (key findings): {results}...
- Conclusions (from discussion): {discussion}...

Requirements:
1. Single paragraph, 150-250 words
2. No citations
3. Structured: background, methods, results, conclusions
4. Emphasize significance and novelty
5. Use active voice where possible

Return as JSON with:
- "content": The abstract text
"""

    abstract = await structured_output(
        config.writer_model,
        "You are an expert scientific writer for Nature journal.",
        abstract_prompt,
        Abstract,
    )

    return abstract
