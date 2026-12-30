import logging
import re
import unicodedata
from pathlib import Path
from shutil import copyfileobj
from typing import BinaryIO
from uuid import uuid4

from app.core.config import ROOT
from app.core.errors import NotFound

UPLOADS = ROOT / "backend" / "uploads"
logger = logging.getLogger(__name__)


def safe_name(name: str | None) -> str | None:
    """Keep the original basename only. Storage always uses a separate UUID."""
    base = (name or "").replace("\\", "/").split("/")[-1]
    base = "".join(
        "_" if unicodedata.category(c) in {"Cc", "Cf"} or c in '<>:"|?*' else c for c in base
    )
    base = base.strip().rstrip(" .")
    if not base or base in {".", ".."}:
        return None
    if re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])", base.split(".")[0]):
        base = "_" + base
    # Leave room for the original extension on filesystems with a 255-byte limit.
    if len(base.encode()) > 240:
        suffix = Path(base).suffix
        if len(suffix.encode()) > 60:
            suffix = ""
        base = base.encode()[: 240 - len(suffix.encode())].decode(errors="ignore") + suffix
    return base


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
