"""
生成Methods部分
"""

from typing import List

from pydantic import BaseModel

from masterbrain.agents import structured_output
from masterbrain.endpoints.paper_generation.logic.config import Configuration


class Methods(BaseModel):
    """Methods部分"""

    content: str


async def generate_methods(
    protocols_content: List[str], config: Configuration
) -> Methods:
    """
    生成Methods部分

    Args:
        protocols_content: Protocol原始内容列表
        config: 配置

    Returns:
        Methods内容
    """
    # 合并所有protocol内容
    protocols_text = "\n\n---\n\n".join(
        [f"Protocol {i + 1}:\n{content}" for i, content in enumerate(protocols_content)]
    )

    methods_prompt = f"""Write a detailed Methods section for a Nature journal research paper based on the experimental protocols.

Experimental Protocols:
{protocols_text}

Requirements:
1. Organize by subsections (e.g., "Cell Culture", "Drug Treatment", "Statistical Analysis")
2. Write in past tense
3. Include all relevant details for reproducibility
4. Specify materials, reagents, and equipment
5. Describe statistical methods
6. Follow Nature journal format
7. Format the output as scientific prose, not as bullet points.

Return as JSON with:
- "content": The methods markdown text, directly start with #### subsection title ...
"""

    methods = await structured_output(
        config.writer_model,
        "You are an expert scientific writer for Nature journal.",
        methods_prompt,
        Methods,
    )

    return methods
