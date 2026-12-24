"""Start powerbi-modeling-mcp over stdio for MCP clients (used by `.mcp.json`).

- Windows: runs the bundled `tools/powerbi-modeling-mcp/powerbi-modeling-mcp.exe`.
- Linux: runs the same version from npm via `npx` (no Power BI Desktop there,
  so only TMDL folders and remote models can be opened).

Command-line arguments are passed on to the server. stdout belongs to the MCP
protocol: never print to it from this file.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

# Keep in step with the bundled .exe.
NPM_PACKAGE = "@microsoft/powerbi-modeling-mcp@1.0.1"
BUNDLED_EXE = (
    Path(__file__).resolve().parent.parent
    / "tools"
    / "powerbi-modeling-mcp"
    / "powerbi-modeling-mcp.exe"
)


def server_command() -> list[str]:
    if sys.platform == "win32":
        if not BUNDLED_EXE.exists():
            sys.exit(f"powerbi-modeling-mcp.exe not found at: {BUNDLED_EXE}")
        return [str(BUNDLED_EXE)]
    npx = shutil.which("npx")
    if not npx:
        sys.exit("npx not found: install Node.js to run powerbi-modeling-mcp on this platform.")
    return [npx, "-y", NPM_PACKAGE]


if __name__ == "__main__":
    try:
        sys.exit(subprocess.call([*server_command(), "--start", *sys.argv[1:]]))
    except KeyboardInterrupt:
        sys.exit(130)
