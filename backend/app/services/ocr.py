"""Optional local macOS Vision OCR. No uploaded filename or bytes in command arguments."""

import json
import platform
import subprocess
import sys
import tempfile
from functools import cache
from pathlib import Path
from threading import Lock

from fastapi import HTTPException

MAX_SCAN_PAGES = 12
SOURCE = Path(__file__).with_name("vision_ocr.swift")
_busy = Lock()


@cache
def ocr_available() -> bool:
    if sys.platform != "darwin" or not SOURCE.is_file():
        return False
    try:
        if int(platform.mac_ver()[0].split(".")[0]) < 12:
            return False
        # Check for already installed tools without triggering Apple's installer.
        return (
            subprocess.run(
                ["/usr/bin/xcode-select", "-p"],
                timeout=3,
                capture_output=True,
            ).returncode
            == 0
            and Path("/usr/bin/swiftc").is_file()
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


@cache
def _helper():
    # Compile the bundled source once per server process in a private directory.
    # Only the binary is kept. The temporary directory is removed at shutdown.
    temp = tempfile.TemporaryDirectory(prefix="contextai-vision-")
    try:
        subprocess.run(
            ["/usr/bin/swiftc", str(SOURCE), "-o", str(Path(temp.name) / "reader")],
            check=True,
            timeout=60,
            capture_output=True,
        )
    except (OSError, subprocess.SubprocessError):
        temp.cleanup()
        raise HTTPException(503, "本机暂时无法启动文字识别。请改用可复制文字的文件。") from None
    return temp


def recognize(data: bytes, numbers: list[int] | None = None) -> list[str]:
    if numbers is not None and len(numbers) > MAX_SCAN_PAGES:
        raise HTTPException(413, f"每次最多识别 {MAX_SCAN_PAGES} 页扫描件，请分批上传。")
    if not ocr_available():
        raise HTTPException(422, "本机不支持照片识别，请上传能复制文字的 PDF 或文档。")
    if not _busy.acquire(timeout=1):
        raise HTTPException(503, "正在识别另一份文件，请稍后再试。")
    try:
        args = ["image"] if numbers is None else ["pdf", *map(str, numbers)]
        count = 1 if numbers is None else len(numbers)
        proc = subprocess.run(
            [str(Path(_helper().name) / "reader"), *args],
            input=data,
            capture_output=True,
            timeout=12 + 4 * count,
            check=True,
        )
        result = json.loads(proc.stdout)
        if (
            not isinstance(result, list)
            or len(result) != count
            or not all(isinstance(s, str) for s in result)
        ):
            raise ValueError()
        return result
    except subprocess.TimeoutExpired:
        raise HTTPException(422, "识别时间过长，请按页分开上传。") from None
    except (OSError, ValueError, subprocess.SubprocessError):
        raise HTTPException(422, "无法识别这份文件，请换一张清晰的照片或上传文字版。") from None
    finally:
        _busy.release()
