"""In-memory validation for uploaded question images; no permanent storage."""
from __future__ import annotations
import base64
from io import BytesIO

from PIL import Image, UnidentifiedImageError

ALLOWED_IMAGE_TYPES = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000


class ImageInputError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def validate_image(image_bytes: bytes, content_type: str) -> str:
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise ImageInputError("unsupported_image_type", "Upload a JPEG, PNG, or WebP image.")
    if not isinstance(image_bytes, bytes) or not image_bytes:
        raise ImageInputError("invalid_image", "The uploaded image is empty or invalid.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ImageInputError("image_too_large", "The image exceeds the 10 MB size limit.")
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            if image.format != ALLOWED_IMAGE_TYPES[content_type]:
                raise ImageInputError("image_type_mismatch", "Image content does not match its declared type.")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ImageInputError("image_too_large", "The image dimensions exceed the supported limit.")
            image.verify()
        # Verify pixel data without writing or retaining a file.
        with Image.open(BytesIO(image_bytes)) as image:
            image.load()
    except ImageInputError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageInputError("image_unreadable", "The image is invalid or unreadable.") from exc
    return "data:" + content_type + ";base64," + base64.b64encode(image_bytes).decode("ascii")
