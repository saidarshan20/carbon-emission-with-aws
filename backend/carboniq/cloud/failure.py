"""Receive Lambda's final async failure notification, including runtime timeouts."""
from urllib.parse import unquote_plus
from .errors import ApiError
from .service import get_service
from .worker import KEY_PATTERN


def handler(event, context):
    service = get_service()
    for record in event.get("requestPayload", {}).get("Records", []):
        info = record.get("s3", {})
        if info.get("bucket", {}).get("name") != service.config.bucket:
            continue
        obj = info.get("object", {})
        match = KEY_PATTERN.fullmatch(unquote_plus(obj.get("key", "")))
        if not match or not obj.get("versionId"):
            continue
        try:
            service.repository.abandon(*match.groups(), obj["versionId"])
        except ApiError as exc:
            if exc.status != 404:
                raise
    return {"status": "failure_recorded"}
