"""
生成论文题目
"""

from typing import List

from pydantic import BaseModel

from masterbrain.agents import structured_output
from masterbrain.endpoints.paper_generation.logic.config import Configuration


class PaperTitle(BaseModel):
    """论文题目"""

    content: str


async def generate_title(
    protocols_content: List[str], config: Configuration
) -> PaperTitle:
    """
    生成论文题目

    Args:
        protocols_content: Protocol原始内容列表
        config: 配置对象

    Returns:
        论文题目
    """
    # 合并所有protocol内容
    protocols_text = "\n\n---\n\n".join(
        [f"Protocol {i + 1}:\n{content}" for i, content in enumerate(protocols_content)]
    )

    system_prompt = f"""You are an expert scientific writer specialized in creating Nature journal paper titles.

Based on the experimental protocols provided below, generate a compelling research paper title that:
1. Accurately reflects the scientific content
2. Is concise (maybe 10-15 words)
3. Uses active voice when possible
4. Includes key terms for discoverability
5. Follows Nature journal style

Experimental Protocols:
{protocols_text}

Return your response as a JSON object with:
- "content": The title
"""

    result = await structured_output(
        config.writer_model,
        system_prompt,
        "Generate the paper title based on the protocols provided.",
        PaperTitle,
    )

    return result
