"""Apply on-disk PBIP changes to the open Power BI Desktop, without the "Apply external changes" click.

Talks to the Desktop Bridge of Power BI Desktop directly: Windows only, nothing to install.
Scripts that write a report call `apply_changes()` themselves.

Usage: python harness/scripts/desktop_bridge.py status
       python harness/scripts/desktop_bridge.py reload <Name.Report | Name.pbip> [--model] [--discard-unsaved]
       python harness/scripts/desktop_bridge.py watch <Name.Report | Name.pbip> [--discard-unsaved]
       python harness/scripts/desktop_bridge.py screenshot <Name.Report | Name.pbip> <output folder> [--page <page>]

reload: apply what is on disk now. --model also reloads the semantic model.
watch:  apply every later edit, whatever program makes it. Stop with Ctrl+C.
A reload drops unsaved work in Desktop, so nothing is reloaded while there is any, unless --discard-unsaved.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, BinaryIO, Callable, Dict, List, Optional, Tuple

PIPE_DIR = "\\\\.\\pipe\\"
PIPE_PREFIX = "pbi-desktop-bridge-"
STATE, RELOAD, SNAPSHOT = "application.state.get/v1", "file.reload/v1", "report.snapshot.capture/v1"
TIMEOUT_S = 60
INTERVAL_S = 1

UNSAVED = (
    "Power BI Desktop đang có thay đổi chưa lưu, nạp lại sẽ làm mất chúng nên chưa áp dụng. "
    "Nếu cần giữ: đừng bấm Save (sẽ ghi đè file vừa sửa), hãy ghi lại các thay đổi đó trước. "
    "Nếu không cần: chạy lại với --discard-unsaved.")


class BridgeError(RuntimeError):
    def __init__(self, message: str, retry_after: Optional[float] = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after  # seconds; None = trying again does not help


class ConnectionLost(BridgeError):
    """The connection cannot be used any more."""


# --- Protocol: JSON-RPC 2.0 with Content-Length headers, over a named pipe ---

def write_message(stream: BinaryIO, message: Dict[str, Any]) -> None:
    body = json.dumps(message).encode("utf-8")
    stream.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)


def read_exactly(stream: BinaryIO, size: int) -> bytes:
    data = bytearray()
    while len(data) < size:
        chunk = stream.read(size - len(data))
        if not chunk:
            raise ConnectionLost("mất kết nối với Power BI Desktop")
        data += chunk
    return bytes(data)


def read_message(stream: BinaryIO) -> Dict[str, Any]:
    header = b""
    while not header.endswith(b"\r\n\r\n"):
        header += read_exactly(stream, 1)
    length = re.search(rb"content-length:\s*(\d+)", header, re.IGNORECASE)
    if not length:
        raise BridgeError("Power BI Desktop trả lời sai định dạng")
    return json.loads(read_exactly(stream, int(length.group(1))))


class Desktop:
    """One open Power BI Desktop window."""

    def __init__(self, pid: int, stream: Optional[BinaryIO] = None) -> None:
        self.pid = pid
        self.stream = stream or open(f"{PIPE_DIR}{PIPE_PREFIX}{pid}", "r+b", buffering=0)

    def __enter__(self) -> "Desktop":
        return self

    def __exit__(self, *_: Any) -> None:
        self.stream.close()

    def _exchange(self, method: str, args: Dict[str, Any]) -> Dict[str, Any]:
        request = str(uuid.uuid4())
        write_message(self.stream, {"jsonrpc": "2.0", "id": request, "method": method, "params": {
            "client": "pbi-harness", "clientActivityId": request, "args": args}})
        while True:
            answer = read_message(self.stream)
            if answer.get("id") == request and "method" not in answer:
                break
        if "error" in answer:
            data = answer["error"].get("data") or {}
            retry = (data.get("retryAfterMs") or 500) / 1000 if data.get("retryable") is True else None
            raise BridgeError(data.get("message") or answer["error"].get("message", "lỗi không rõ"), retry)
        return answer.get("result") or {}

    def call(self, method: str, args: Optional[Dict[str, Any]] = None, timeout: float = TIMEOUT_S) -> Dict[str, Any]:
        deadline = time.monotonic() + timeout
        while True:
            outcome: Dict[str, Any] = {}

            def run() -> None:
                try:
                    outcome["result"] = self._exchange(method, args or {})
                except Exception as error:  # handed to the caller below
                    outcome["error"] = error

            # Reading a pipe cannot be interrupted, so it runs aside.
            worker = threading.Thread(target=run, daemon=True)
            worker.start()
            worker.join(max(0.0, deadline - time.monotonic()))
            if worker.is_alive():
                raise ConnectionLost(f"Power BI Desktop không trả lời sau {timeout:g} giây")
            error = outcome.get("error")
            if error is None:
                return outcome["result"]
            retry = getattr(error, "retry_after", None)
            if retry is None or time.monotonic() + retry > deadline:
                raise error
            time.sleep(retry)

    def state(self, timeout: float = TIMEOUT_S) -> Dict[str, Any]:
        return self.call(STATE, timeout=timeout)

    def reload(self, model: bool = False) -> None:
        if not self.call(RELOAD, {"reloadModelDefinition": model}).get("success"):
            raise BridgeError("Power BI Desktop từ chối nạp lại báo cáo")

    def screenshot(self, page_id: str, scale: int = 1) -> bytes:
        payload = self.call(SNAPSHOT, {"pageId": page_id, "scale": scale}).get("payload")
        if not payload:
            raise BridgeError(f"không chụp được trang {page_id}")
        return base64.b64decode(payload)


# --- Finding the window that shows a report ----------------------------------

def report_folder(path: Path) -> Path:
    """The .Report folder of a .Report or .pbip path."""
    return path.with_suffix(".Report") if path.suffix.lower() == ".pbip" else path


def opened_report(current_file: str) -> Optional[Path]:
    """The .Report folder of the file open in Desktop; None for a .pbix or an unsaved report."""
    path = Path(current_file) if current_file else None
    if path is None:
        return None
    if path.suffix.lower() == ".pbip":
        try:
            artifacts = json.loads(path.read_text(encoding="utf-8-sig")).get("artifacts", [])
            return path.parent / next(a["report"]["path"] for a in artifacts if "report" in a)
        except (OSError, ValueError, KeyError, StopIteration):
            return path.with_suffix(".Report")
    return next((p for p in (path, *path.parents) if p.suffix.lower() == ".report"), None)


def desktop_pids() -> List[int]:
    if sys.platform != "win32":
        return []
    names = (name[len(PIPE_PREFIX):] for name in os.listdir(PIPE_DIR) if name.startswith(PIPE_PREFIX))
    return sorted(int(name) for name in names if name.isdigit())


def find_desktops(report: Path) -> List[int]:
    """Process ids of the windows that show this report."""
    wanted = os.path.normcase(report_folder(report).resolve())
    found = []
    for pid in desktop_pids():
        try:
            with Desktop(pid) as desktop:
                folder = opened_report(desktop.state(timeout=10).get("currentFilePath", ""))
        except (OSError, BridgeError):
            continue
        if folder and os.path.normcase(folder.resolve()) == wanted:
            found.append(pid)
    return found


def connect(report: Path) -> Desktop:
    pids = find_desktops(report)
    if not pids:
        raise BridgeError("báo cáo này chưa mở trong Power BI Desktop, hoặc bản Desktop chưa có Desktop Bridge")
    if len(pids) > 1:
        raise BridgeError("báo cáo này đang mở ở nhiều cửa sổ Power BI Desktop; hãy đóng bớt")
    return Desktop(pids[0])


# --- Reloading ---------------------------------------------------------------

def apply_changes(report: Path, model: bool = False, discard_unsaved: bool = False) -> Tuple[bool, str]:
    """Show the files on disk in the open report. Returns (applied, message); never raises, as the files are written."""
    try:
        with connect(report) as desktop:
            if desktop.state().get("hasUnsavedChanges") is True and not discard_unsaved:
                return False, UNSAVED
            desktop.reload(model)
    except (OSError, BridgeError) as error:
        return False, f"Chưa tự áp dụng vào Power BI Desktop: {error}."
    return True, "Đã áp dụng vào Power BI Desktop đang mở."


def snapshot(*folders: Path) -> Dict[Path, Tuple[int, int]]:
    """Files with their time and size. `.pbi` holds Desktop's own cache and settings."""
    files = {}
    for folder in folders:
        for path in folder.rglob("*"):
            if ".pbi" in path.relative_to(folder).parts:
                continue
            try:
                stat = path.stat()
            except FileNotFoundError:  # deleted meanwhile
                continue
            if path.is_file():
                files[path] = (stat.st_mtime_ns, stat.st_size)
    return files


def invalid_json(files: List[Path]) -> Optional[Path]:
    for path in files:
        if path.suffix.lower() in {".json", ".pbir", ".pbism"} and path.exists():
            try:
                json.loads(path.read_text(encoding="utf-8-sig"))
            except ValueError:
                return path
    return None


class Watcher:
    """Reloads Desktop when project files change. Call `tick()` repeatedly.

    A change is applied once the files are the same in two ticks, so a multi-file edit causes one reload.
    """

    def __init__(self, desktop: Any, report: Path, model: Path, discard_unsaved: bool = False,
                 log: Callable[[str], None] = print) -> None:
        self.desktop, self.folders, self.model = desktop, (report, model), model
        self.discard_unsaved, self.log = discard_unsaved, log
        self.applied = self.previous = snapshot(*self.folders)
        self.was_unsaved = False
        self.last_notice = ""

    def notice(self, message: str) -> None:
        if message != self.last_notice:
            self.log(message)
        self.last_notice = message

    def tick(self) -> str:
        unsaved = self.desktop.state().get("hasUnsavedChanges") is True
        saved_in_desktop = self.was_unsaved and not unsaved
        self.was_unsaved = unsaved
        current = snapshot(*self.folders)
        if saved_in_desktop:
            # Desktop wrote these files itself, so it already shows them.
            self.applied = self.previous = current
            self.last_notice = ""
            return "saved-in-desktop"
        settled = current == self.previous
        self.previous = current
        changed = [p for p in {*self.applied, *current} if self.applied.get(p) != current.get(p)]
        if not changed:
            return "idle"
        if not settled:
            return "settling"
        broken = invalid_json(changed)
        if broken:
            self.notice(f"Chưa áp dụng: JSON sai cú pháp trong {broken}")
            return "invalid-json"
        if unsaved and not self.discard_unsaved:
            self.notice(UNSAVED)
            return "unsaved"
        # Marked first: a rejected reload is reported once, then waits for the next edit.
        self.applied = current
        self.last_notice = ""
        with_model = any(self.model in path.parents for path in changed)
        self.desktop.reload(with_model)
        self.log(f"Đã áp dụng {len(changed)} file{' (cả semantic model)' if with_model else ''}")
        return "reloaded"


def watch(report: Path, discard_unsaved: bool) -> None:
    with connect(report) as desktop:
        model = desktop.state().get("semanticModelDir") or report.with_suffix(".SemanticModel")
        watcher = Watcher(desktop, report, Path(model), discard_unsaved)
        print(f"Đang theo dõi {report}\nBấm Ctrl+C để dừng.")
        while True:
            try:
                watcher.tick()
            except ConnectionLost:
                raise
            except BridgeError as error:
                print(f"Lỗi: {error}", file=sys.stderr)
            time.sleep(INTERVAL_S)


def take_screenshots(report: Path, output: Path, only: Optional[str]) -> None:
    pages = [json.loads(p.read_text(encoding="utf-8-sig")) for p in sorted(report.glob("definition/pages/*/page.json"))]
    pages = [p for p in pages if only is None or only.casefold() in (p["displayName"].casefold(), p["name"].casefold())]
    if not pages:
        raise BridgeError("không tìm thấy trang nào")
    output.mkdir(parents=True, exist_ok=True)
    with connect(report) as desktop:
        for page in pages:
            # The page name may repeat, its id may not.
            title = re.sub(r"[^\w-]+", "_", page["displayName"])
            path = output / f"{title}_{page['name'][:8]}.png"
            try:
                path.write_bytes(desktop.screenshot(page["name"]))
            except ConnectionLost as error:
                raise ConnectionLost(f"{error}. Cửa sổ thu nhỏ thì không chụp được, hãy mở nó lên") from error
            print(f"Đã chụp {path}")


def print_status() -> None:
    pids = desktop_pids()
    if not pids:
        print("Không có cửa sổ Power BI Desktop nào có Desktop Bridge.")
    for pid in pids:
        try:
            with Desktop(pid) as desktop:
                state = desktop.state(timeout=10)
            unsaved = "có thay đổi chưa lưu" if state.get("hasUnsavedChanges") is True else "đã lưu"
            print(f"{pid}  {unsaved}  {state.get('currentFilePath') or '(chưa lưu thành file)'}")
        except (OSError, BridgeError) as error:
            print(f"{pid}  không đọc được: {error}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    for name in ("reload", "watch", "screenshot"):
        command = commands.add_parser(name)
        command.add_argument("report", type=Path)
        if name == "screenshot":
            command.add_argument("output", type=Path)
            command.add_argument("--page")
        else:
            command.add_argument("--discard-unsaved", action="store_true")
        if name == "reload":
            command.add_argument("--model", action="store_true")
    args = parser.parse_args()
    if args.command == "status":
        print_status()
        return 0
    report = report_folder(args.report).resolve()
    if not (report / "definition").is_dir():
        print(f"Không phải thư mục .Report định dạng PBIR: {report}", file=sys.stderr)
        return 2
    try:
        if args.command == "reload":
            broken = invalid_json(list(snapshot(report)))
            if broken:
                raise BridgeError(f"JSON sai cú pháp trong {broken}")
            applied, message = apply_changes(report, args.model, args.discard_unsaved)
            print(message, file=sys.stdout if applied else sys.stderr)
            return 0 if applied else 1
        if args.command == "watch":
            watch(report, args.discard_unsaved)
        take_screenshots(report, args.output, args.page)
    except KeyboardInterrupt:
        return 0
    except (OSError, BridgeError) as error:
        print(f"Lỗi: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
