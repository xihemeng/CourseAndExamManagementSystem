import logging
import re
from pathlib import Path
from shutil import copyfileobj
from typing import BinaryIO
from uuid import uuid4

from app.core.config import ROOT
from app.core.errors import NotFound

UPLOADS = ROOT / "backend" / "uploads"
logger = logging.getLogger(__name__)


def _path(key: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}", key):
        raise NotFound("附件不存在")
    return UPLOADS / key


def download(key: str | None) -> Path:
    if not key:
        raise NotFound("此答卷没有附件")
    path = _path(key)
    if path.is_symlink() or not path.is_file():
        raise NotFound("附件不存在")
    return path


def discard(key: str) -> None:
    try:
        _path(key).unlink(missing_ok=True)
    except (OSError, NotFound):
        logger.warning("未能清理已失效的作业附件", exc_info=True)


def store(source: BinaryIO) -> str:
    # Never use the client-supplied path or expose uploads as a static directory.
    UPLOADS.mkdir(parents=True, exist_ok=True)
    key = uuid4().hex
    target = _path(key).open("xb")
    try:
        with target:
            copyfileobj(source, target)
    except Exception:
        discard(key)
        raise
    return key
