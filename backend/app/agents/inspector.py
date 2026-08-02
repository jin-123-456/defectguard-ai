"""Inspector Agent — CV-powered defect detection and analysis.

Handles image-based quality inspection tasks: calls YOLOv8 inference,
interprets results, generates defect descriptions with severity assessment.
"""


import logging
from typing import Any


from app.agents.state import AgentState

logger = logging.getLogger(__name__)


async def inspector_node(state: AgentState) -> dict[str, Any]:
    """Inspector Agent node: process images and report defects.

    This agent:
    1. Checks for attached images (image_keys in state)
    2. Calls YOLOv8 inference via cv_tools
    3. Interprets detection results into natural language
    4. Assesses severity and suggests next steps
    """
    messages = state.get("messages", [])
    image_keys = state.get("image_keys", [])
    user_id = state.get("user_id", 0)

    # Get the last user message
    user_message = ""
    for msg in reversed(messages):
        if (isinstance(msg, dict) and msg.get("role") == "human"):
            user_message = msg.get("content", "")
            break

    # --- Case 1: No images attached ---
    if not image_keys:
        response = (
            "请上传产品图片，我将使用 YOLOv8 检测模型为您识别以下缺陷：\n\n"
            "🔍 **可检测缺陷类型**：\n"
            "- 划痕及表面痕迹\n"
            "- 裂纹及结构损伤\n"
            "- 凹陷及变形\n"
            "- 色差及污渍\n"
            "- 缺件\n"
            "- 错位\n"
            "- 毛刺及粗糙边缘\n"
            "- 表面污染\n"
            "- 腐蚀痕迹\n\n"
            "每个检测结果包含置信度分数和严重程度评级（严重/主要/轻微）。"
        )
        return {
            "messages": [{"role": "assistant", "content": response}],
            "inspector_result": {"status": "no_images"},
        }

    # --- Case 2: Process images ---
    try:
        # Call CV tools for each image
        detections = []
        for image_key in image_keys:
            result = await _run_detection(image_key, user_id)
            detections.append(result)

        # Build response
        total_defects = sum(d.get("total_defects", 0) for d in detections)
        critical = sum(d.get("critical_count", 0) for d in detections)
        major = sum(d.get("major_count", 0) for d in detections)
        minor = sum(d.get("minor_count", 0) for d in detections)

        if total_defects == 0:
            response = "✅ **未检测到缺陷**。该产品符合质量标准。"
        else:
            lines = [
                f"## 🔍 缺陷检测结果",
                f"",
                f"**摘要**：在 {len(image_keys)} 张图像中共检测到 {total_defects} 个缺陷。",
                f"",
                f"| 严重程度 | 数量 |",
                f"|----------|------|",
            ]
            if critical:
                lines.append(f"| 🔴 严重 | {critical} |")
            if major:
                lines.append(f"| 🟠 主要 | {major} |")
            if minor:
                lines.append(f"| 🟡 轻微 | {minor} |")

            lines.append("")
            lines.append("### 详细发现")
            lines.append("")

            for i, det in enumerate(detections):
                if det.get("defects"):
                    lines.append(f"**图像 {i+1}** ({det.get('image_width', '?')}x{det.get('image_height', '?')}px):")
                    for d in det["defects"]:
                        emoji = {"critical": "🔴", "major": "🟠", "minor": "🟡"}.get(d["severity"], "⚪")
                        lines.append(
                            f"- {emoji} **{d['defect_type']}** ({d['severity']}) — "
                            f"置信度: {d['confidence']:.1%}"
                        )
                        if d.get("description"):
                            lines.append(f"  - {d['description']}")
                        lines.append(
                            f"  - 位置: x={d['bbox']['x']:.2f}, y={d['bbox']['y']:.2f}, "
                            f"w={d['bbox']['w']:.2f}, h={d['bbox']['h']:.2f}"
                        )
                    lines.append("")

            lines.append("---")
            lines.append("💡 **下一步**：您可以让我生成详细质检报告、查询相关质量标准、或建议改进措施。")

            response = "\n".join(lines)

        return {
            "messages": [{"role": "assistant", "content": response}],
            "inspector_result": {
                "status": "completed",
                "total_defects": total_defects,
                "detections": detections,
            },
        }

    except Exception as e:
        logger.exception("Inspector Agent error")
        return {
            "messages": [{"role": "assistant", "content": f"⚠️ Inspection error: {str(e}}")],
            "error": str(e),
        }


async def _run_detection(image_key: str, user_id: int) -> dict[str, Any]:
    """Run YOLOv8 defect detection on a single image.

    Returns detection result dict compatible with the CVService output format.
    """
    from app.core.storage import get_storage
    from app.services.cv_service import CVService

    storage = get_storage()
    cv = CVService()

    # Download and detect
    image_data = storage.download_file(image_key)
    result = cv.detect(image_data)

    return result
