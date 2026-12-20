from collections import defaultdict
from io import BytesIO
from pathlib import Path
import logging
import threading
import time

import numpy as np
from django.conf import settings
from PIL import Image, UnidentifiedImageError


logger = logging.getLogger(__name__)
_MODEL = None
_MODEL_LOCK = threading.Lock()
_MAX_IMAGE_BYTES = 5 * 1024 * 1024
_MAX_IMAGE_PIXELS = 20_000_000
_MAX_IMAGE_EDGE = 1280

# These are COCO detection labels that have a conservative match to the existing catalog.
# None means that the catalog's generic Other item should carry the detected label.
COCO_CATALOG_MAP = {
    "backpack": ("Books & Educational Materials", "School bags", None),
    "handbag": ("Clothing & Accessories", "Bags", None),
    "suitcase": ("Clothing & Accessories", "Bags", None),
    "book": ("Books & Educational Materials", "Other", "Book"),
    "bottle": ("Household Essentials", "Other", "Bottle"),
    "cup": ("Household Essentials", "Mugs", None),
    "bowl": ("Household Essentials", "Bowls", None),
    "chair": ("Furniture", "Chairs", None),
    "couch": ("Furniture", "Other", "Couch"),
    "bed": ("Furniture", "Beds", None),
    "dining table": ("Furniture", "Tables", None),
    "laptop": ("Electronics & Technology", "Laptops", None),
    "mouse": ("Electronics & Technology", "Computer mice", None),
    "keyboard": ("Electronics & Technology", "Keyboards", None),
    "cell phone": ("Electronics & Technology", "Other", "Cell phone"),
    "microwave": ("Kitchen & Appliances", "Small kitchen appliances", None),
    "oven": ("Kitchen & Appliances", "Small kitchen appliances", None),
    "toaster": ("Kitchen & Appliances", "Toasters", None),
    "refrigerator": ("Kitchen & Appliances", "Refrigerators", None),
    "teddy bear": ("Toys & Children's Essentials", "Toys", None),
    "toothbrush": ("Hygiene & Personal Care", "Toothbrushes", None),
}


class LocalImageAnalysisError(Exception):
    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind


def _get_model():
    global _MODEL
    with _MODEL_LOCK:
        if _MODEL is not None:
            return _MODEL
        weights_path = Path(settings.YOLO26_WEIGHTS_PATH)
        if not weights_path.is_file():
            raise LocalImageAnalysisError(
                "model_unavailable",
                "Local image recognition is not installed. Please contact support or enter the item details manually.",
            )
        try:
            from ultralytics import YOLO

            model = YOLO(str(weights_path))
            model.to("cpu")
            _MODEL = model
            logger.info("Loaded local YOLO26n weights for CPU inference")
            return _MODEL
        except Exception as error:
            logger.error("Could not load local YOLO26n model (%s)", type(error).__name__)
            raise LocalImageAnalysisError(
                "model_unavailable",
                "Local image recognition could not be started. Please enter the item details manually.",
            ) from error


def _prepare_image(image_bytes, mime_type):
    if len(image_bytes) > _MAX_IMAGE_BYTES:
        raise LocalImageAnalysisError("invalid_image", "Image must be 5 MB or smaller.")
    expected_formats = {"image/jpeg": "JPEG", "image/png": "PNG"}
    expected_format = expected_formats.get(mime_type)
    if expected_format is None:
        raise LocalImageAnalysisError("invalid_image", "Upload a JPG, JPEG, or PNG image.")
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            if image.format != expected_format:
                raise LocalImageAnalysisError("invalid_image", "The uploaded file is not a supported image.")
            if image.width * image.height > _MAX_IMAGE_PIXELS:
                raise LocalImageAnalysisError("invalid_image", "Image dimensions must not exceed 20 megapixels.")
            image = image.convert("RGB")
            image.thumbnail((_MAX_IMAGE_EDGE, _MAX_IMAGE_EDGE), Image.Resampling.BILINEAR)
            return np.asarray(image), image.width, image.height
    except LocalImageAnalysisError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
        raise LocalImageAnalysisError("invalid_image", "The uploaded file is not a valid image.") from error


def analyze_local_image(*, image_bytes, mime_type, catalog):
    image_array, image_width, image_height = _prepare_image(image_bytes, mime_type)
    model = _get_model()
    started = time.perf_counter()
    try:
        with _MODEL_LOCK:
            results = model.predict(
                source=image_array,
                device="cpu",
                imgsz=640,
                conf=settings.YOLO26_CONFIDENCE_THRESHOLD,
                verbose=False,
            )
    except Exception as error:
        logger.error("Local YOLO26n inference failed (%s)", type(error).__name__)
        raise LocalImageAnalysisError(
            "inference_failed",
            "Local image recognition failed. Your image is unchanged; you can try again or enter the details manually.",
        ) from error
    inference_ms = round((time.perf_counter() - started) * 1000, 1)

    boxes = results[0].boxes
    detections = []
    grouped = defaultdict(list)
    if boxes is not None:
        for box in boxes:
            class_id = int(box.cls.item())
            label = str(results[0].names[class_id]).strip().casefold()
            confidence = float(box.conf.item())
            if confidence < settings.YOLO26_CONFIDENCE_THRESHOLD:
                continue
            coordinates = [round(float(value), 1) for value in box.xyxy[0].tolist()]
            detection = {
                "label": label,
                "confidence": round(confidence, 4),
                "bounding_box": {
                    "x1": coordinates[0],
                    "y1": coordinates[1],
                    "x2": coordinates[2],
                    "y2": coordinates[3],
                    "image_width": image_width,
                    "image_height": image_height,
                },
                "category_mapped": label in COCO_CATALOG_MAP,
            }
            detections.append(detection)
            if label in COCO_CATALOG_MAP:
                grouped[label].append(detection)

    catalog_lookup = {
        (entry["category_name"], entry["name"]): entry
        for entry in catalog
    }
    suggestions = []
    for label, instances in sorted(
        grouped.items(),
        key=lambda entry: max(detection["confidence"] for detection in entry[1]),
        reverse=True,
    ):
        category_name, item_name, custom_name = COCO_CATALOG_MAP[label]
        catalog_item = catalog_lookup.get((category_name, item_name))
        if catalog_item is None:
            continue
        confidence = max(detection["confidence"] for detection in instances)
        quantity = len(instances) if len(instances) > 1 else None
        description = (
            f"YOLO26n detected {len(instances)} instances of {label}."
            if len(instances) > 1
            else f"YOLO26n detected {label}."
        )
        suggestions.append({
            "catalog_item": catalog_item["id"],
            "catalog_item_name": catalog_item["name"],
            "item_name": custom_name or catalog_item["name"],
            "category": catalog_item["category_id"],
            "category_name": catalog_item["category_name"],
            "category_label": catalog_item["category_name"],
            "custom_item_name": custom_name or "",
            "description": description,
            "quantity": quantity,
            "unit": None,
            "condition": "Not assessed",
            "detected_objects": [label],
            "confidence": confidence,
            "bounding_boxes": [detection["bounding_box"] for detection in instances],
        })

    logger.info(
        "Local YOLO26n analysis completed with %d detections and %d catalog suggestions in %.1f ms",
        len(detections),
        len(suggestions),
        inference_ms,
    )
    return {
        "items": suggestions[:5],
        "detected_objects": detections,
        "model": "yolo26n",
        "inference_ms": inference_ms,
        "image_width": image_width,
        "image_height": image_height,
    }
