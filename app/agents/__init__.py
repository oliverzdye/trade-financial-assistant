"""Agent 架构：解读类功能的职责划分与编排。

- llm.py          DeepSeek 客户端（真实调用，带重试/超时/token 控制）
- context.py      上下文裁剪器（按任务按需取字段、截断条款，控制输入长度）
- prompts.py      精简提示词模板
- orchestrator.py 编排器：加载→裁剪→建提示→调用→缓存→后处理
"""
from .orchestrator import ResearchAgent, run_assist

__all__ = ["ResearchAgent", "run_assist"]
