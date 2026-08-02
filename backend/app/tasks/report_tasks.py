"""Celery tasks for async report generation."""


import logging

from app.core.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def generate_report_task(self, report_id: int) -> dict:
    """Generate an inspection report (PDF/Excel) asynchronously."""
    import asyncio

    async def _run():
        from app.core.database import async_session_factory
        from app.models.report import InspectionReport, ReportStatus
        from app.core.storage import get_storage
        from sqlalchemy import select

        async with async_session_factory() as db:
            result = await db.execute(select(InspectionReport).where(InspectionReport.id == report_id))
            report = result.scalar_one_or_none()
            if not report:
                raise ValueError(f"Report {report_id} not found")

            try:
                # Generate report content
                content = await _generate_report_content(report, db)

                # Upload to storage
                storage = get_storage()
                import uuid
                storage_key = f"reports/{report.user_id}/{report.uuid}.{report.format.value}"
                storage.upload_file(
                    content.encode("utf-8") if isinstance(content, str) else content,
                    storage_key,
                    "application/pdf" if report.format.value == "pdf" else "application/octet-stream",
                )

                report.storage_key = storage_key
                report.file_size = len(content) if isinstance(content, bytes) else len(content.encode("utf-8"))
                report.status = ReportStatus.COMPLETED
                await db.commit()

                return {"report_id": report_id, "status": "completed", "storage_key": storage_key}

            except Exception as e:
                logger.exception("Report generation failed: %s", report_id)
                report.status = ReportStatus.FAILED
                report.error_message = str(e)
                await db.commit()
                raise

    return asyncio.run(_run())


async def _generate_report_content(report: "InspectionReport", db) -> str:
    """Generate report content based on report type and format."""
    from app.models.inspection import InspectionSession
    from sqlalchemy import select

    # Fetch related inspections
    inspections = []
    for insp_id in (report.inspection_ids or []):
        result = await db.execute(select(InspectionSession).where(InspectionSession.id == insp_id))
        insp = result.scalar_one_or_none()
        if insp:
            inspections.append(insp)

    # Build report data
    if report.format.value == "markdown":
        return _generate_markdown_report(report, inspections)
    elif report.format.value == "pdf":
        return _generate_pdf_report(report, inspections)
    else:
        return f"Report: {report.title}\nGenerated at: {report.created_at}"


def _generate_markdown_report(report, inspections) -> str:
    """Generate a Markdown inspection report."""
    lines = [
        f"# {report.title}",
        f"",
        f"**Generated**: {report.created_at.strftime('%Y-%m-%d %H:%M:%S')}",
        f"**Report Type**: {report.report_type}",
        f"**Total Inspections**: {len(inspections)}",
        f"",
        f"---",
        f"",
        f"## Summary",
        f"",
    ]

    total_defects = sum(i.total_defects for i in inspections)
    total_critical = sum(i.critical_count for i in inspections)
    total_major = sum(i.major_count for i in inspections)
    total_minor = sum(i.minor_count for i in inspections)

    lines.extend([
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Total Defects | {total_defects} |",
        f"| Critical | {total_critical} |",
        f"| Major | {total_major} |",
        f"| Minor | {total_minor} |",
        f"",
        f"## Inspection Details",
        f"",
    ])

    for insp in inspections:
        lines.extend([
            f"### Inspection #{insp.id}",
            f"- **Status**: {insp.status.value}",
            f"- **Defects Found**: {insp.total_defects}",
            f"- **Processing Time**: {insp.processing_time_ms}ms",
            f"- **Model**: {insp.model_version}",
            f"",
        ])

    return "\n".join(lines)


def _generate_pdf_report(report, inspections) -> bytes:
    """Generate a PDF report using WeasyPrint."""
    try:
        from weasyprint import HTML

        html_content = f"""
        <html>
        <head><meta charset="utf-8"><title>{report.title}</title>
        <style>
            body {{ font-family: sans-serif; margin: 40px; }}
            h1 {{ color: #1a1a2e; }}
            table {{ border-collapse: collapse; width: 100%; margin: 20px 0; }}
            th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
            th {{ background-color: #f0f0f0; }}
            .critical {{ color: red; font-weight: bold; }}
            .major {{ color: orange; }}
            .minor {{ color: #666; }}
        </style></head>
        <body>
            <h1>{report.title}</h1>
            <p>Generated: {report.created_at.strftime('%Y-%m-%d %H:%M')}</p>
            <p>Total Inspections: {len(inspections)}</p>
            <p>Total Defects: {sum(i.total_defects for i in inspections)}</p>
        </body>
        </html>
        """

        return HTML(string=html_content).write_pdf()
    except ImportError:
        # Fallback: return markdown as bytes
        return _generate_markdown_report(report, inspections).encode("utf-8")
