"""Download YOLOv8 model weights for DefectGuard AI.

Usage: python scripts/download_models.py [--model yolov8n]
"""

import argparse
import logging
import os
import sys

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

MODELS_DIR = os.path.join(os.path.dirname(__file__), "..", "backend", "models")


def download_model(model_name: str = "yolov8n") -> str:
    """Download a YOLOv8 model from Ultralytics.

    Args:
        model_name: Model variant — yolov8n, yolov8s, yolov8m, yolov8l, yolov8x

    Returns:
        Path to the downloaded model file.
    """
    os.makedirs(MODELS_DIR, exist_ok=True)

    logger.info("Downloading %s model...", model_name)

    try:
        from ultralytics import YOLO

        # This triggers automatic download from Ultralytics servers
        model = YOLO(f"{model_name}.pt")
        logger.info("✓ Model %s downloaded successfully", model_name)
        logger.info("  Location: %s", os.path.abspath(f"{model_name}.pt"))
        return os.path.abspath(f"{model_name}.pt")

    except ImportError:
        logger.error("✗ Ultralytics not installed. Run: pip install ultralytics")
        sys.exit(1)
    except Exception as e:
        logger.error("✗ Download failed: %s", e)
        logger.info("  Manual download: https://github.com/ultralytics/assets/releases")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Download YOLOv8 model weights")
    parser.add_argument(
        "--model",
        default="yolov8n",
        choices=["yolov8n", "yolov8s", "yolov8m", "yolov8l", "yolov8x"],
        help="YOLOv8 model variant (default: yolov8n)",
    )
    args = parser.parse_args()

    logger.info("=" * 50)
    logger.info("DefectGuard AI - Model Download")
    logger.info("=" * 50)

    download_model(args.model)

    logger.info("")
    logger.info("✓ Done! Model ready for defect detection.")
    logger.info("")


if __name__ == "__main__":
    main()
