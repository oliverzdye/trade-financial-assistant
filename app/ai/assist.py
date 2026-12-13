"""AI 辅助研究 · 对外门面：仅转交 Agent 编排器，返回真实 DeepSeek 调用结果。
未配置密钥或调用失败时明确报错，绝不回退到演示/模拟内容。"""
from ..agents import run_assist

TASKS = ("explain_rule", "extract_elements", "missing_facts", "relate_cases",
         "compare_schemes", "draft_report")


def assist(task: str, context_type: str, context_id: str, question: str = "") -> dict:
    if task not in TASKS:
        return {"ok": False, "error": f"task 取值：{TASKS}"}
    try:
        return run_assist(task, context_type, context_id, question)
    except Exception as e:
        return {"ok": False, "engine": "deepseek", "cached": False, "error": str(e),
                "engine_note": "DeepSeek 调用失败；未生成任何模拟/演示内容。请检查网络或密钥配置。"}
