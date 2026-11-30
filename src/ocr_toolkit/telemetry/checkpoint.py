"""Private, append-only progress for one collection under the state directory lock."""

import json
import os
import uuid
from typing import Any

from ocr_toolkit.common.filesystem import fsync_directory

from .snapshot import _id, _invalid_number, unique_fields
from .state import MAX_BYTES, TelemetryError, _file_info

NAME = ".collect-progress"


def _line(value: dict[str, Any]) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        + b"\n"
    )


class Checkpoint:
    def __init__(self, directory: int) -> None:
        self.directory = directory
        self.header: dict[str, Any] = {}
        self.records: dict[tuple[int, int], dict[str, Any]] = {}
        self.refreshed: set[tuple[int, int]] = set()
        self.completed = 0
        self.size = 0
        try:
            fd = os.open(NAME, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        except FileNotFoundError:
            return
        with os.fdopen(fd, "rb+") as stream:
            info = os.fstat(fd)
            _file_info(info)
            if info.st_size > MAX_BYTES:
                raise TelemetryError("Collection checkpoint exceeds the size limit.")
            for line in stream:
                if not line.endswith(b"\n"):
                    stream.truncate(self.size)
                    os.fsync(fd)
                    break
                value = json.loads(
                    line, object_pairs_hook=unique_fields, parse_constant=_invalid_number
                )
                if not self.size:
                    if not isinstance(value, dict) or not isinstance(value.get("identity"), dict):
                        raise TelemetryError("Invalid collection checkpoint header.")
                    projects = value["identity"].get("projects")
                    if not isinstance(projects, list) or not all(
                        type(project) is int and 0 < project < 2**63 for project in projects
                    ):
                        raise TelemetryError("Invalid collection checkpoint project scope.")
                    self.header = value
                else:
                    key = (_id(value, "project_id"), _id(value, "iid"))
                    if value.pop("_checkpoint_refreshed", False) is True:
                        self.refreshed.add(key)
                    self.records[key] = value
                    self.completed = len(self.records)
                self.size += len(line)
        if not self.size:
            self.finish()

    def bind(self, identity: dict[str, Any], started: str) -> str:
        if self.header:
            if self.header["identity"] != identity:
                raise TelemetryError(
                    "The unfinished collection belongs to another account, scope or snapshot. "
                    "Resume its original command or choose a fresh state directory."
                )
            return self.header["started"]
        self.header = {"identity": identity, "started": started}
        self._append(self.header, create=True)
        fsync_directory(self.directory)
        return started

    def save(self, record: dict[str, Any], *, refreshed: bool = False) -> None:
        key = (record["project_id"], record["iid"])
        if self.records.get(key) == record and (not refreshed or key in self.refreshed):
            return
        self._append(
            {**record, "_checkpoint_refreshed": True} if refreshed else record, create=False
        )
        if refreshed:
            self.refreshed.add(key)
        self.records[key] = record
        self.completed = len(self.records)

    def _append(self, value: dict[str, Any], *, create: bool) -> None:
        line = _line(value)
        if self.size + len(line) > MAX_BYTES:
            if create:
                raise TelemetryError("Collection checkpoint exceeds the size limit.")
            self._compact(value)
            return
        flags = os.O_WRONLY | os.O_NOFOLLOW | os.O_APPEND | os.O_NONBLOCK
        if create:
            flags |= os.O_CREAT | os.O_EXCL
        fd = os.open(NAME, flags, 0o600, dir_fd=self.directory)
        with os.fdopen(fd, "ab") as stream:
            if create:
                os.fchmod(fd, 0o600)
            info = os.fstat(fd)
            _file_info(info)
            if info.st_size != self.size:
                raise TelemetryError("Collection checkpoint changed during collection.")
            stream.write(line)
            stream.flush()
            os.fsync(fd)
        self.size += len(line)

    def _compact(self, replacement: dict[str, Any]) -> None:
        """Keep the last observation per MR without invalidating an interrupted update."""

        records = {**self.records, (replacement["project_id"], replacement["iid"]): replacement}
        name = ".progress-" + uuid.uuid4().hex
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        fd = os.open(name, flags, 0o600, dir_fd=self.directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                os.fchmod(fd, 0o600)
                stream.write(_line(self.header))
                for key, record in records.items():
                    line = _line(
                        {**record, "_checkpoint_refreshed": True}
                        if key in self.refreshed
                        else record
                    )
                    if stream.tell() + len(line) > MAX_BYTES:
                        raise TelemetryError("Collection checkpoint exceeds the size limit.")
                    stream.write(line)
                stream.flush()
                os.fsync(fd)
                size = stream.tell()
            os.replace(name, NAME, src_dir_fd=self.directory, dst_dir_fd=self.directory)
            self.size = size
            fsync_directory(self.directory)
        finally:
            try:
                os.unlink(name, dir_fd=self.directory)
            except FileNotFoundError:
                pass

    def finish(self) -> None:
        os.unlink(NAME, dir_fd=self.directory)
        fsync_directory(self.directory)
