# -*- coding: utf-8 -*-
"""Safe, previewable file operations supported by Windows 7 / Python 3.8."""

import os
import uuid
from collections import Counter


class BatchRenameError(RuntimeError):
    pass


class BatchRenameCancelled(BatchRenameError):
    pass


def _path_key(path):
    # Windows paths are case-insensitive; use the same rule on every test host.
    return os.path.normcase(os.path.abspath(path)).casefold()


def _same_path_spelling(path_a, path_b):
    """Compare normalized paths while preserving case for case-only renames."""
    return os.path.abspath(os.path.normpath(path_a)) == os.path.abspath(os.path.normpath(path_b))


def _safe_name(stem, extension):
    invalid = set('<>:"/\\|?*')
    cleaned = "".join("_" if ch in invalid or ord(ch) < 32 else ch for ch in str(stem or ""))
    cleaned = cleaned.rstrip(" .")
    if not cleaned:
        cleaned = "Filee"
    if cleaned.split(".", 1)[0].upper() in {
        "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
        "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
    }:
        cleaned += "_file"
    return cleaned + extension


def plan_batch_rename(paths, prefix="", suffix="", find_text="", replace_text="", numbering=False):
    """Return a preview plan and block duplicate, existing, or unsafe destinations."""
    source_paths = [os.path.abspath(os.fspath(path)) for path in paths]
    source_keys = [_path_key(path) for path in source_paths]
    duplicate_sources = {key for key, count in Counter(source_keys).items() if count > 1}
    rows = []
    for index, source in enumerate(source_paths, 1):
        name = os.path.basename(source.rstrip(os.sep))
        stem, extension = os.path.splitext(name)
        if os.path.isdir(source):
            stem, extension = name, ""
        if find_text:
            stem = stem.replace(str(find_text), str(replace_text))
        new_stem = str(prefix) + stem + str(suffix)
        if numbering:
            new_stem += "_{0:03d}".format(index)
        destination = os.path.join(os.path.dirname(source), _safe_name(new_stem, extension))
        new_name = os.path.basename(destination)
        adjusted = new_name != new_stem + extension
        rows.append({"source": source, "destination": destination, "old_name": name,
                     "new_name": new_name, "status": "adjusted" if adjusted else "ready",
                     "detail": "Nama diperbaiki" if adjusted else "Siap"})

    changed_source_keys = {_path_key(row["source"]) for row in rows
                           if not _same_path_spelling(row["source"], row["destination"])}
    target_keys = [_path_key(row["destination"]) for row in rows]
    duplicate_targets = {key for key, count in Counter(target_keys).items() if count > 1}

    for row in rows:
        source_key = _path_key(row["source"])
        target_key = _path_key(row["destination"])
        if source_key in duplicate_sources:
            row.update(status="blocked", detail="Sumber duplikat")
        elif not os.path.lexists(row["source"]):
            row.update(status="blocked", detail="File hilang")
        elif os.name == "nt" and len(os.path.abspath(row["destination"])) >= 260:
            row.update(status="blocked", detail="Terlalu panjang")
        elif _same_path_spelling(row["source"], row["destination"]):
            row.update(status="unchanged", detail="Tetap")
        elif target_key in duplicate_targets:
            row.update(status="blocked", detail="Bentrok")
        elif os.path.lexists(row["destination"]) and target_key not in changed_source_keys:
            row.update(status="blocked", detail="Nama dipakai")

    # A folder and one of its descendants cannot be renamed together safely.
    selected_dirs = [row["source"] for row in rows if os.path.isdir(row["source"])]
    for parent in selected_dirs:
        parent_key = _path_key(parent).rstrip("\\/") + os.sep
        for row in rows:
            child_key = _path_key(row["source"])
            if child_key != _path_key(parent) and child_key.startswith(parent_key):
                row.update(status="blocked", detail="Pilih folder atau isinya saja")
                for parent_row in rows:
                    if _path_key(parent_row["source"]) == _path_key(parent):
                        parent_row.update(status="blocked", detail="Pilih folder atau isinya saja")
    return rows


def apply_batch_rename(plan, cancel_check=None, progress_callback=None):
    """Apply a preflighted rename plan with same-directory staging and rollback."""
    rows = list(plan or [])
    blocked = [row for row in rows if row.get("status") == "blocked"]
    if blocked:
        raise BatchRenameError("Perbaiki benturan atau sumber sebelum menerapkan.")
    changed = [row for row in rows if row.get("status") != "unchanged"
               and not _same_path_spelling(row["source"], row["destination"])]
    if not changed:
        raise BatchRenameError("Tidak ada nama yang berubah.")

    sources = {_path_key(row["source"]) for row in changed}
    for row in changed:
        if not os.path.lexists(row["source"]):
            raise BatchRenameError("Sumber berubah setelah pratinjau: " + row["old_name"])
        if os.path.lexists(row["destination"]) and _path_key(row["destination"]) not in sources:
            raise BatchRenameError("Nama sudah dipakai setelah pratinjau: " + row["new_name"])

    staged = []
    placed = []

    def check_cancelled():
        if cancel_check is not None and cancel_check():
            raise BatchRenameCancelled("Dibatalkan oleh pengguna.")

    try:
        check_cancelled()
        total = max(1, len(changed))
        for index, row in enumerate(changed, 1):
            check_cancelled()
            folder = os.path.dirname(row["source"])
            while True:
                temp_path = os.path.join(folder, ".filee_rename_" + uuid.uuid4().hex)
                if not os.path.lexists(temp_path):
                    break
            try:
                os.rename(row["source"], temp_path)
            except OSError as exc:
                raise BatchRenameError("{0} -> {1}: {2}".format(row["old_name"], row["new_name"], exc))
            staged.append((row, temp_path))
            if progress_callback is not None:
                progress_callback(int(45 * index / total), "Menyiapkan: " + row["old_name"])
        for index, (row, temp_path) in enumerate(staged, 1):
            check_cancelled()
            try:
                os.rename(temp_path, row["destination"])
            except OSError as exc:
                raise BatchRenameError("{0} -> {1}: {2}".format(row["old_name"], row["new_name"], exc))
            placed.append((row, row["destination"]))
            if progress_callback is not None:
                progress_callback(45 + int(55 * index / total), "Mengganti nama: " + row["new_name"])
        check_cancelled()
    except Exception as exc:
        rollback_errors = []
        for row, destination in reversed(placed):
            try:
                temp_path = next(path for staged_row, path in staged if staged_row is row)
                os.rename(destination, temp_path)
            except Exception as rollback_exc:
                rollback_errors.append("{0} -> {1}: {2}; lokasi sementara: {3}".format(
                    row["old_name"], row["new_name"], rollback_exc, temp_path))
        for row, temp_path in reversed(staged):
            try:
                if os.path.lexists(temp_path):
                    os.rename(temp_path, row["source"])
            except Exception as rollback_exc:
                rollback_errors.append("{0} -> {1}: {2}; file sementara tertinggal: {3}".format(
                    row["old_name"], row["new_name"], rollback_exc, temp_path))
        message = ("Rename dibatalkan dan pemulihan dicoba: " if isinstance(exc, BatchRenameCancelled)
                   else "Rename gagal dan pemulihan dicoba: ") + str(exc)
        if rollback_errors:
            message += " | Pemulihan manual diperlukan untuk: " + "; ".join(rollback_errors)
        if isinstance(exc, BatchRenameCancelled):
            raise BatchRenameCancelled(message)
        raise BatchRenameError(message)

    return [(row["source"], row["destination"]) for row in changed]
