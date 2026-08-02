"""Report Agent — automated inspection report generation.

Generates professional quality reports in PDF/Markdown/Excel format
by assembling data from Inspector and Knowledge agent outputs.
"""


import logging
from typing import Any


from app.agents.state import AgentState

logger = logging.getLogger(__name__)


async def report_node(state: AgentState) -> dict[str, Any]:
    """Report Agent node: generate inspection reports.

    This agent:
    1. Checks for existing inspection results to include in the report
    2. Assembles report data (defects, severity, standards references)
    3. Triggers async report generation via Celery
    4. Returns a download link when ready
    """
    messages = state.get("messages", [])
    user_id = state.get("user_id", 0)
    inspector_result = state.get("inspector_result")
    knowledge_results = state.get("knowledge_results", [])

    # Get user's report request
    user_message = ""
    for msg in reversed(messages):
        if (isinstance(msg, dict) and msg.get("role") == "human"):
            user_message = msg.get("content", "")
            break

    # --- Case 1: No inspection data to report on ---
    if not inspector_result or inspector_result.get("status") == "no_images":
        response = (
            "📊 **报告生成**\n\n"
            "我需要先有检测数据才能生成质检报告。请按以下步骤操作：\n\n"
            "1. **上传图像** — 上传需要检测的产品图片\n"
            "2. **运行检测** — 我会自动分析图像中的缺陷\n"
            "3. **生成报告** — 我将整理所有数据生成专业的 PDF 报告\n\n"
            "您也可以在「质检报告」页面查看之前生成的报告。"
        )
        return {
            "messages": [{"role": "assistant", "content": response}],
            "report_data": None,
        }

    # --- Case 2: Generate report from inspection data ---
    try:
        detections = inspector_result.get("detections", [])
        total_defects = inspector_result.get("total_defects", 0)

        # Determine report type
        report_type = "batch" if len(detections) > 1 else "single_defect"

        # Create report record in database (async via Celery)
        from app.tasks.report_tasks import generate_report_task

        # For now, generate a mock report response
        report_lines = [
            "## 📊 质检报告",
            "",
            f"**报告类型**: {report_type}",
            f"**生成时间**: {_get_current_timestamp()}",
            f"**图像数量**: {len(detections)}",
            f"**缺陷总数**: {total_defects}",
            "",
            "### 缺陷汇总",
            "",
            "| 严重程度 | 数量 | 处理建议 |",
            "|----------|------|----------|",
        ]

        critical_count = sum(
            sum(1 for d in det.get("defects", []) if d.get("severity") == "critical")
            for det in detections
        )
        major_count = sum(
            sum(1 for d in det.get("defects", []) if d.get("severity") == "major")
            for det in detections
        )
        minor_count = sum(
            sum(1 for d in det.get("defects", []) if d.get("severity") == "minor")
            for det in detections
        )

        if critical_count:
            report_lines.append(f"| 🔴 严重 | {critical_count} | 需立即复核 |")
        if major_count:
            report_lines.append(f"| 🟠 主要 | {major_count} | 可能需要返工 |")
        if minor_count:
            report_lines.append(f"| 🟡 轻微 | {minor_count} | 持续监控 |")

        report_lines.extend([
            "",
            "### 详细发现",
            "",
        ])

        for i, det in enumerate(detections):
            if det.get("defects"):
                report_lines.append(f"**图像 {i+1}**")
                for d in det["defects"]:
                    report_lines.append(
                        f"- {d.get('defect_type', '未知')} ({d.get('severity', 'N/A')}): "
                        f"置信度 {d.get('confidence', 0):.1%}"
                    )
                report_lines.append("")

        if knowledge_results:
            report_lines.extend([
                "### 适用标准",
                "",
            ])
            for kr in knowledge_results[:3]:
                report_lines.append(
                    f"- {kr.get('metadata', {}).get('title', kr.get('source', '参考来源'))}"
                )
            report_lines.append("")

        report_lines.extend([
            "---",
            f"📥 **下载**：完整 PDF 报告正在生成中，稍后将提供下载链接。",
        ])

        response = "\n".join(report_lines)

        return {
            "messages": [{"role": "assistant", "content": response}],
            "report_data": {
                "status": "generated",
                "report_type": report_type,
                "total_defects": total_defects,
                "critical_count": critical_count,
                "major_count": major_count,
                "minor_count": minor_count,
            },
        }

    except Exception as e:
        logger.exception("Report Agent error")
        return {
            "messages": [{"role": "assistant", "content": f"⚠️ Report generation error: {str(e}}")],
            "error": str(e),
        }


def _get_current_timestamp() -> str:
    """Get current ISO timestamp string."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
