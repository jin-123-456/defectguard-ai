"""Report tools for the Report Agent — PDF/Excel generation and formatting."""


import logging
from typing import Optional, Any


logger = logging.getLogger(__name__)


def generate_inspection_report(
    user_id: int,
    report_type: str = "single_defect",
    format: str = "pdf",
    inspection_ids: Optional[list[int]] = None,
    title: Optional[str] = None,
) -> dict[str, Any]:
    """Generate a quality inspection report.

    Triggers async report generation via Celery. The report will include
    defect summaries, annotated images, severity distribution, and
    comparison against quality standards.

    Args:
        user_id: The user requesting the report
        report_type: Type of report — 'single_defect', 'batch', 'shift_summary'
        format: Output format — 'pdf', 'markdown', 'excel'
        inspection_ids: List of inspection session IDs to include
        title: Custom report title

    Returns:
        Dict with report_id, task_id, and status for tracking.
    """
    import asyncio

    async def _create():
        from app.core.database import async_session_factory
        from app.models.report import InspectionReport, ReportFormat
        from app.tasks.report_tasks import generate_report_task

        async with async_session_factory() as db:
            report = InspectionReport(
                user_id=user_id,
                title=title or f"Inspection Report — {report_type}",
                report_type=report_type,
                format=ReportFormat(format),
                inspection_ids=inspection_ids or [],
            )
            db.add(report)
            await db.commit()
            await db.refresh(report)

            task = generate_report_task.delay(report.id)

            return {
                "report_id": report.id,
                "uuid": report.uuid,
                "task_id": task.id,
                "status": "generating",
                "format": format,
            }

    return asyncio.run(_create())


def format_defect_table(defects: list[dict[str, Any]]) -> str:
    """Format defect detection results into a markdown table.

    Args:
        defects: List of defect dicts from the Inspector Agent

    Returns:
        Markdown-formatted table string.
    """
    if not defects:
        return "No defects to display."

    lines = [
        "| # | Defect Type | Severity | Confidence | Location |",
        "|---|-------------|----------|------------|----------|",
    ]

    for i, d in enumerate(defects, 1):
        bbox = d.get("bbox", {})
        location = f"({bbox.get('x', 0):.2f}, {bbox.get('y', 0):.2f})"
        lines.append(
            f"| {i} | {d.get('defect_type', 'N/A')} | "
            f"{d.get('severity', 'N/A')} | "
            f"{d.get('confidence', 0):.1%} | "
            f"{location} |"
        )

    return "\n".join(lines)
