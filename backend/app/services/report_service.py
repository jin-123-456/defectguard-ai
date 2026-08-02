"""Report generation service — creates real PDF/Markdown inspection reports."""


def generate_report_sync(user_id: int, title: str, report_type: str = "batch", inspection_ids=None, format: str = "pdf") -> dict:
    """Fully sync report generation — safe to call from async contexts."""
    if inspection_ids is None:
        inspection_ids = []

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session
    from app.models.inspection import InspectionSession
    from app.models.report import InspectionReport, ReportFormat, ReportStatus
    from app.core.storage import get_storage
    import time

    engine = create_engine("sqlite:///./defectguard.db", connect_args={"check_same_thread": False})
    time.sleep(0.3)  # Brief wait for main connection to release

    for attempt in range(5):
        try:
            with Session(engine) as db:
                inspections = []
                for insp_id in inspection_ids:
                    insp = db.get(InspectionSession, insp_id)
                    if insp:
                        inspections.append(insp)
                if not inspections:
                    insp = db.execute(
                        select(InspectionSession)
                        .where(InspectionSession.user_id == user_id)
                        .order_by(InspectionSession.created_at.desc()).limit(1)
                    ).scalar_one_or_none()
                    if insp:
                        inspections = [insp]
                    else:
                        raise ValueError("没有检测数据，请先进行缺陷检测再生成报告")

                report = InspectionReport(user_id=user_id, title=title, report_type=report_type,
                    format=ReportFormat(format), status=ReportStatus.GENERATING,
                    inspection_ids=[i.id for i in inspections])
                db.add(report)
                db.flush()

                defect_summary = _build_defect_summary(inspections)
                md = _render_markdown_report(title, report_type, inspections, defect_summary)

                if format == "pdf":
                    content = _render_pdf(title, md)
                    ext, ct = "pdf", "application/pdf"
                else:
                    content = md.encode("utf-8")
                    ext, ct = "md", "text/markdown"

                storage = get_storage()
                storage_key = f"reports/{user_id}/{report.uuid}.{ext}"
                storage.upload_file(content, storage_key, ct)

                report.storage_key = storage_key
                report.file_size = len(content)
                report.report_data = defect_summary
                report.status = ReportStatus.COMPLETED
                db.commit()

                return {
                    "report_id": report.id, "uuid": report.uuid, "status": "completed",
                    "storage_key": storage_key, "download_url": storage.get_public_url(storage_key),
                    "file_size": len(content),
                }
        except Exception as e:
            if "database is locked" in str(e) and attempt < 4:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


async def generate_report(
    user_id: int,
    title: str,
    report_type: str,
    inspection_ids: list[int],
    format: str = "pdf",
    knowledge_refs=None,
) -> dict[str, Any]:
    """Generate an inspection report, with retry for SQLite lock."""

    import sqlite3
    from app.models.inspection import InspectionSession
    from app.models.report import InspectionReport, ReportFormat, ReportStatus
    from app.core.storage import get_storage
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    # Use sync SQLite connection to avoid async lock conflicts
    _sync_engine = create_engine("sqlite:///./defectguard.db", connect_args={"check_same_thread": False})

    last_err = None
    for attempt in range(5):
        try:
            with Session(_sync_engine) as db:
                # Fetch inspections
                inspections = []
                for insp_id in inspection_ids:
                    result = db.execute(
                        select(InspectionSession).where(InspectionSession.id == insp_id))
                    insp = result.scalar_one_or_none()
                    if insp:
                        inspections.append(insp)

                if not inspections:
                    result = db.execute(
                        select(InspectionSession)
                        .where(InspectionSession.user_id == user_id)
                        .order_by(InspectionSession.created_at.desc()).limit(1))
                    insp = result.scalar_one_or_none()
                    if insp:
                        inspections = [insp]
                    else:
                        raise ValueError("没有检测数据，请先进行缺陷检测再生成报告")

                # Create report
                report = InspectionReport(
                    user_id=user_id, title=title, report_type=report_type,
                    format=ReportFormat(format), status=ReportStatus.GENERATING,
                    inspection_ids=[i.id for i in inspections])
                db.add(report)
                db.flush()

                # Generate content
                defect_summary = _build_defect_summary(inspections)
                md = _render_markdown_report(title, report_type, inspections, defect_summary, knowledge_refs)

                if format == "pdf":
                    content = _render_pdf(title, md)
                    ext, ct = "pdf", "application/pdf"
                else:
                    content = md.encode("utf-8")
                    ext, ct = "md", "text/markdown"

                storage = get_storage()
                storage_key = f"reports/{user_id}/{report.uuid}.{ext}"
                storage.upload_file(content, storage_key, ct)

                report.storage_key = storage_key
                report.file_size = len(content)
                report.report_data = defect_summary
                report.status = ReportStatus.COMPLETED
                db.commit()

                logger.info("Report %s: %d bytes", report.uuid, len(content))
                return {
                    "report_id": report.id, "uuid": report.uuid,
                    "status": "completed", "storage_key": storage_key,
                    "download_url": storage.get_public_url(storage_key),
                    "file_size": len(content),
                }

        except Exception as e:
            last_err = e
            if "database is locked" in str(e) and attempt < 2:
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            raise

    raise last_err or RuntimeError("Report generation failed")


def _build_defect_summary(inspections: list) -> dict:
    total = sum(i.total_defects or 0 for i in inspections)
    type_counts: dict[str, int] = {}
    for insp in inspections:
        for d in (insp.defects or []):
            type_counts[d.defect_type] = type_counts.get(d.defect_type, 0) + 1
    return {
        "total_defects": total,
        "critical": sum(i.critical_count or 0 for i in inspections),
        "major": sum(i.major_count or 0 for i in inspections),
        "minor": sum(i.minor_count or 0 for i in inspections),
        "by_type": type_counts,
        "total_inspections": len(inspections),
    }


def _render_markdown_report(title, report_type, inspections, summary, knowledge_refs=None) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    type_labels = {"scratch": "划痕", "crack": "裂纹", "dent": "凹陷",
                   "discoloration": "色差", "missing_component": "缺件",
                   "misalignment": "错位", "burr": "毛刺", "contamination": "污染",
                   "deformation": "变形", "corrosion": "腐蚀"}
    sev_labels = {"critical": "严重", "major": "主要", "minor": "轻微"}

    lines = [f"# {title}", "",
             f"| 项目 | 内容 |", f"|------|------|",
             f"| 报告类型 | {report_type} |", f"| 生成时间 | {now} |",
             f"| 检测图像 | {summary['total_inspections']} |",
             f"| 缺陷总数 | {summary['total_defects']} |", "",
             f"## 严重度分布", "",
             f"| 严重程度 | 数量 |", f"|----------|------|",
             f"| 严重 | {summary['critical']} |",
             f"| 主要 | {summary['major']} |",
             f"| 轻微 | {summary['minor']} |", ""]

    if summary["by_type"]:
        lines += ["## 缺陷类型", "",
                  "| 缺陷类型 | 数量 |", "|----------|------|"]
        for t, c in sorted(summary["by_type"].items(), key=lambda x: -x[1]):
            lines.append(f"| {type_labels.get(t, t)} | {c} |")
        lines.append("")

    for i, insp in enumerate(inspections, 1):
        lines += [f"## 检测详情 #{i}", "",
                  f"- 时间: {insp.created_at}", f"- 模型: {insp.model_version or 'yolov8n'}",
                  f"- 耗时: {insp.processing_time_ms}ms", ""]
        if insp.defects:
            lines += ["| # | 缺陷类型 | 严重程度 | 置信度 |",
                       "|---|----------|----------|--------|"]
            for j, d in enumerate(insp.defects, 1):
                sev = sev_labels.get(d.severity.value, str(d.severity)) if hasattr(d.severity, 'value') else str(d.severity)
                lines.append(f"| {j} | {type_labels.get(d.defect_type, d.defect_type)} | {sev} | {d.confidence:.1%} |")
            lines.append("")

    lines += ["---", "*本报告由 DefectGuard AI 自动生成*"]
    return "\n".join(lines)


def _render_pdf(title: str, md: str) -> bytes:
    """Generate PDF using fpdf2 (pure Python, no system deps)."""
    from fpdf import FPDF
    import re

    pdf = FPDF()
    pdf.add_page()

    # Use Chinese font (simhei.ttf is a single .ttf, most compatible with fpdf2)
    font_name = "Helvetica"
    for fpath in ["C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/simsun.ttc", "C:/Windows/Fonts/msyh.ttc"]:
        if __import__("os").path.exists(fpath):
            try:
                pdf.add_font("CN", "", fpath)
                pdf.add_font("CN", "B", fpath)
                font_name = "CN"
                break
            except Exception:
                pass

    pdf.set_font(font_name, "", 10)
    pdf.set_auto_page_break(True, 20)

    # Parse markdown to simple PDF
    use_bold = True
    try: pdf.set_font(font_name, "B", 10)  # test bold
    except: use_bold = False

    for line in md.split("\n"):
        line = line.strip()
        if not line:
            pdf.ln(4)
            continue
        if line.startswith("# "):
            pdf.set_font(font_name, "B" if use_bold else "", 16)
            pdf.cell(0, 10, line[2:], ln=True)
            pdf.set_font(font_name, "", 10)
        elif line.startswith("## "):
            pdf.set_font(font_name, "B" if use_bold else "", 13)
            pdf.cell(0, 8, line[3:], ln=True)
            pdf.set_font(font_name, "", 10)
        elif line.startswith("|") and "---" not in line:
            # Table row — simple space-separated
            cells = [c.strip() for c in line.split("|") if c.strip()]
            col_w = (pdf.w - 30) / max(len(cells), 1)
            for cell in cells:
                pdf.cell(col_w, 6, cell[:30], border=1)
            pdf.ln()
        else:
            # Clean markdown syntax
            text = re.sub(r'\*\*(.+?)\*\*', r'\1', line)
            text = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', text)
            text = text.replace("*", "").replace("> ", "")
            if text.strip():
                try:
                    pdf.multi_cell(0, 5, text)
                except Exception:
                    pdf.cell(0, 5, text[:80], ln=True)

    return bytes(pdf.output())


def _md2html(md: str) -> str:
    import re
    h = md
    for i in range(3, 0, -1):
        h = re.sub(rf'^{"#"*i} (.+)$', rf'<h{i}>\1</h{i}>', h, flags=re.MULTILINE)
    h = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', h)
    h = h.replace('\n\n', '</p><p>')
    h = '<p>' + h + '</p>'
    return h
