from __future__ import annotations

import base64
import csv
import hashlib
import io
import zipfile
from pathlib import Path


NAME = "search-as-code"
PACKAGE_NAMES = ["search_as_code", "sac_bench"]
MODULE_NAME = "search_as_code"
VERSION = "0.1.0"
DIST_INFO = f"{MODULE_NAME}-{VERSION}.dist-info"


def get_requires_for_build_editable(config_settings=None) -> list[str]:
    return []


def get_requires_for_build_wheel(config_settings=None) -> list[str]:
    return []


def prepare_metadata_for_build_editable(
    metadata_directory: str,
    config_settings=None,
) -> str:
    return _write_dist_info(Path(metadata_directory))


def prepare_metadata_for_build_wheel(
    metadata_directory: str,
    config_settings=None,
) -> str:
    return _write_dist_info(Path(metadata_directory))


def build_editable(
    wheel_directory: str,
    config_settings=None,
    metadata_directory: str | None = None,
) -> str:
    project_root = Path(__file__).resolve().parent
    wheel_name = _wheel_name()
    wheel_path = Path(wheel_directory) / wheel_name
    records: list[tuple[str, bytes]] = []

    source_root = (project_root / "src").resolve()
    records.append((f"_{MODULE_NAME}.pth", f"{source_root}\n".encode()))
    records.extend(_dist_info_files())
    _write_wheel(wheel_path, records)
    return wheel_name


def build_wheel(
    wheel_directory: str,
    config_settings=None,
    metadata_directory: str | None = None,
) -> str:
    project_root = Path(__file__).resolve().parent
    wheel_name = _wheel_name()
    wheel_path = Path(wheel_directory) / wheel_name
    records: list[tuple[str, bytes]] = []

    for package_name in PACKAGE_NAMES:
        package_root = project_root / "src" / package_name
        for path in package_root.rglob("*.py"):
            archive_path = Path(package_name) / path.relative_to(package_root)
            records.append((archive_path.as_posix(), path.read_bytes()))

    records.extend(_dist_info_files())
    _write_wheel(wheel_path, records)
    return wheel_name


def _write_dist_info(metadata_root: Path) -> str:
    dist_info = metadata_root / DIST_INFO
    dist_info.mkdir(parents=True, exist_ok=True)
    for name, content in _dist_info_files():
        (metadata_root / name).write_bytes(content)
    (dist_info / "RECORD").write_text("", encoding="utf-8")
    return DIST_INFO


def _dist_info_files() -> list[tuple[str, bytes]]:
    return [
        (f"{DIST_INFO}/METADATA", _metadata()),
        (f"{DIST_INFO}/WHEEL", _wheel_metadata()),
        (f"{DIST_INFO}/entry_points.txt", _entry_points()),
    ]


def _metadata() -> bytes:
    return f"""Metadata-Version: 2.3
Name: {NAME}
Version: {VERSION}
Summary: Composable search primitives for agent-generated retrieval pipelines.
Requires-Python: >=3.10
License-Expression: MIT
""".encode()


def _wheel_metadata() -> bytes:
    return b"""Wheel-Version: 1.0
Generator: search-as-code-build-backend
Root-Is-Purelib: true
Tag: py3-none-any
"""


def _entry_points() -> bytes:
    return b"""[console_scripts]
sac = search_as_code.cli:main
sac-bench = sac_bench.cli:main
sac-openai-oauth = search_as_code.oauth_cli:main
"""


def _write_wheel(wheel_path: Path, records: list[tuple[str, bytes]]) -> None:
    record_rows = []
    with zipfile.ZipFile(wheel_path, "w", compression=zipfile.ZIP_DEFLATED) as wheel:
        for archive_path, content in records:
            wheel.writestr(archive_path, content)
            record_rows.append(_record_row(archive_path, content))

        record_path = f"{DIST_INFO}/RECORD"
        record_rows.append([record_path, "", ""])
        wheel.writestr(record_path, _record_content(record_rows))


def _record_row(archive_path: str, content: bytes) -> list[str]:
    digest = hashlib.sha256(content).digest()
    encoded = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return [archive_path, f"sha256={encoded}", str(len(content))]


def _record_content(rows: list[list[str]]) -> str:
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerows(rows)
    return output.getvalue()


def _wheel_name() -> str:
    return f"{MODULE_NAME}-{VERSION}-py3-none-any.whl"
