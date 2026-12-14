"""
Lightweight stdio MCP JSON-RPC client for Microsoft Power BI Modeling MCP Server.
Uses only Python standard library so it works anywhere without extra dependencies.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional


DEFAULT_MCP_EXE = (
    Path(__file__).resolve().parent.parent
    / "tools"
    / "powerbi-modeling-mcp"
    / "powerbi-modeling-mcp.exe"
)


class PowerBIMCPClient:
    """Stdio JSON-RPC 2.0 client for `powerbi-modeling-mcp.exe`."""

    def __init__(
        self,
        exe_path: Optional[Path | str] = None,
        readonly: bool = True,
        accept_eula: bool = True,
        extra_args: Optional[List[str]] = None,
        timeout: float = 60.0,
    ) -> None:
        self.exe_path = Path(exe_path) if exe_path else DEFAULT_MCP_EXE
        if not self.exe_path.exists():
            raise FileNotFoundError(
                f"powerbi-modeling-mcp.exe not found at: {self.exe_path}"
            )
        self.readonly = readonly
        self.accept_eula = accept_eula
        self.extra_args = extra_args or []
        self.timeout = timeout

        self._proc: Optional[subprocess.Popen[str]] = None
        self._req_id = 0
        self._responses: Dict[int, Dict[str, Any]] = {}
        self._cond = threading.Condition()
        self._stderr_lines: List[str] = []
        self._reader_thread: Optional[threading.Thread] = None
        self._stderr_thread: Optional[threading.Thread] = None
        self._closed = False

    def __enter__(self) -> "PowerBIMCPClient":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def start(self) -> Dict[str, Any]:
        args = [str(self.exe_path), "--start"]
        if self.readonly:
            args.append("--readonly")
        else:
            args.append("--readwrite")
        if self.accept_eula:
            args.append("--accepteula")
        args.extend(self.extra_args)

        env = os.environ.copy()
        if self.accept_eula:
            env["PBI_MODELING_MCP_ACCEPT_EULA"] = "true"

        self._proc = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
        )

        self._reader_thread = threading.Thread(
            target=self._read_stdout, daemon=True
        )
        self._stderr_thread = threading.Thread(
            target=self._read_stderr, daemon=True
        )
        self._reader_thread.start()
        self._stderr_thread.start()

        init_result = self._request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "da-harness-pbi-client",
                    "version": "1.0.0",
                },
            },
        )
        self._notify("notifications/initialized", {})
        return init_result

    def _read_stdout(self) -> None:
        assert self._proc and self._proc.stdout
        for raw_line in self._proc.stdout:
            line = raw_line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(msg, dict) and "id" in msg:
                msg_id = msg["id"]
                with self._cond:
                    self._responses[msg_id] = msg
                    self._cond.notify_all()
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def _read_stderr(self) -> None:
        assert self._proc and self._proc.stderr
        for raw_line in self._proc.stderr:
            self._stderr_lines.append(raw_line.rstrip())

    def _send(self, payload: Dict[str, Any]) -> None:
        assert self._proc and self._proc.stdin
        data = json.dumps(payload, ensure_ascii=False)
        self._proc.stdin.write(data + "\n")
        self._proc.stdin.flush()

    def _notify(self, method: str, params: Dict[str, Any]) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def _request(
        self, method: str, params: Optional[Dict[str, Any]] = None
    ) -> Any:
        self._req_id += 1
        req_id = self._req_id
        payload: Dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
        }
        if params is not None:
            payload["params"] = params

        self._send(payload)

        deadline = time.time() + self.timeout
        with self._cond:
            while req_id not in self._responses:
                if self._closed:
                    err_tail = "\n".join(self._stderr_lines[-20:])
                    raise RuntimeError(
                        f"MCP server closed before responding to {method}.\nStderr:\n{err_tail}"
                    )
                remaining = deadline - time.time()
                if remaining <= 0:
                    err_tail = "\n".join(self._stderr_lines[-20:])
                    raise TimeoutError(
                        f"Timed out waiting for MCP response to {method}.\nStderr:\n{err_tail}"
                    )
                self._cond.wait(timeout=remaining)
            resp = self._responses.pop(req_id)

        if "error" in resp:
            raise RuntimeError(f"MCP error in {method}: {resp['error']}")
        return resp.get("result")

    def list_tools(self) -> List[Dict[str, Any]]:
        result = self._request("tools/list", {})
        return result.get("tools", []) if isinstance(result, dict) else []

    def call_tool(
        self, name: str, arguments: Optional[Dict[str, Any]] = None
    ) -> Any:
        result = self._request(
            "tools/call", {"name": name, "arguments": arguments or {}}
        )
        # Unwrap MCP content blocks into parsed JSON when possible
        if isinstance(result, dict) and "content" in result:
            is_error = bool(result.get("isError"))
            texts: List[str] = []
            for block in result.get("content", []):
                if isinstance(block, dict) and block.get("type") == "text":
                    texts.append(block.get("text", ""))
            combined = "\n".join(texts).strip()
            parsed: Any = combined
            if combined:
                try:
                    parsed = json.loads(combined)
                except json.JSONDecodeError:
                    parsed = combined
            if is_error:
                raise RuntimeError(f"MCP tool '{name}' failed: {parsed}")
            return parsed
        return result

    def close(self) -> None:
        if self._proc:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
            except Exception:
                pass
            try:
                self._proc.terminate()
                self._proc.wait(timeout=5)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None

    @property
    def stderr_log(self) -> str:
        return "\n".join(self._stderr_lines)
