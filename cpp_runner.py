"""Compile & run C++ locally — powers deterministic grading of Informatik
'write' exercises and the in-page sandbox. Binaries are cached by source hash
(grading reruns the same code against several inputs). Runs are capped with
rlimits (5s CPU, 512MB, 1MB output files) + a wall-clock timeout, plenty for
intro-course programs while catching infinite loops."""
from __future__ import annotations

import hashlib
import html
import os
import pty
import re
import resource
import subprocess
import termios
import tempfile
from pathlib import Path

CACHE = Path(tempfile.gettempdir()) / "info-cpp-cache"
CACHE.mkdir(exist_ok=True)

# Headers prepended when wrapping a snippet — everything week 1-13 touches.
STD_INCLUDES = ("#include <iostream>\n#include <string>\n#include <vector>\n"
                "#include <cmath>\n#include <algorithm>\n#include <cassert>\n")


def wrap(code: str) -> str:
    """Make a snippet compilable: full programs (with main) pass through;
    statement-level snippets get standard includes + a main() around them."""
    if re.search(r"\bint\s+main\s*\(", code):
        return code
    lines = code.splitlines()
    inc = [l for l in lines if l.lstrip().startswith("#include")]
    body = [l for l in lines if not l.lstrip().startswith("#include")]
    return (STD_INCLUDES + "\n".join(inc) + "\nint main() {\n"
            + "\n".join(body) + "\nreturn 0;\n}\n")


def _limits():
    resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
    resource.setrlimit(resource.RLIMIT_AS, (512 * 2**20, 512 * 2**20))
    resource.setrlimit(resource.RLIMIT_FSIZE, (2**20, 2**20))


def compile_cpp(code: str) -> tuple[Path | None, str]:
    """Compile (wrapped) source. Returns (binary_path, "") or (None, error)."""
    src_text = wrap(code)
    h = hashlib.sha1(src_text.encode()).hexdigest()[:16]
    binary = CACHE / h
    if binary.exists():
        return binary, ""
    src = CACHE / f"{h}.cpp"
    src.write_text(src_text)
    try:
        p = subprocess.run(
            ["g++", "-std=c++17", "-O1", "-fno-diagnostics-color",
             "-o", str(binary), str(src)],
            capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return None, "compiler timed out"
    if p.returncode != 0:
        # keep the signal: first ~12 error lines, without the temp path noise
        err = "\n".join(l.replace(str(src) + ":", "line ")
                        for l in p.stderr.splitlines()[:12])
        return None, err
    return binary, ""


def run_binary(binary: Path, stdin: str, timeout: float = 4.0) -> dict:
    """Run a compiled binary on stdin. {out, err, timeout: bool, exit}."""
    try:
        p = subprocess.run([str(binary)], input=stdin, capture_output=True,
                           text=True, timeout=timeout, preexec_fn=_limits)
        return {"out": p.stdout, "err": p.stderr[:500], "timeout": False,
                "exit": p.returncode}
    except subprocess.TimeoutExpired:
        return {"out": "", "err": "", "timeout": True, "exit": -1}


def run_source(code: str, stdin: str) -> str:
    """Sandbox entry: compile + run, return a plain-text report (for the UI)."""
    if not code.strip():
        return "nothing to run — write some code first"
    binary, err = compile_cpp(code)
    if not binary:
        return "✗ does not compile:\n" + err
    r = run_binary(binary, stdin)
    if r["timeout"]:
        return "✗ timed out after 4s (infinite loop?)"
    out = r["out"] or "(no output)"
    tail = ""
    if r["exit"] != 0:
        tail = f"\n✗ exited with code {r['exit']}" + (f"\n{r['err']}" if r["err"] else "")
    elif r["err"]:
        tail = f"\nstderr: {r['err']}"
    return out + tail


def spawn_interactive(binary: Path) -> tuple[int, subprocess.Popen]:
    """Spawn a binary on a pty for the live terminal: returns (master_fd, proc).
    Echo is off (the UI echoes typed lines itself) and output newline translation
    is off (no \r\n). Caller reads/writes master_fd and must close it + reap."""
    master, slave = pty.openpty()
    attrs = termios.tcgetattr(slave)
    attrs[3] &= ~termios.ECHO   # lflag
    attrs[1] &= ~termios.ONLCR  # oflag
    termios.tcsetattr(slave, termios.TCSANOW, attrs)
    p = subprocess.Popen([str(binary)], stdin=slave, stdout=slave, stderr=slave,
                         preexec_fn=_limits, close_fds=True, start_new_session=True)
    os.close(slave)
    return master, p


def norm(s: str) -> str:
    """Output comparison: ignore trailing whitespace per line + trailing newlines."""
    return "\n".join(l.rstrip() for l in s.rstrip().splitlines())


def run_html(code: str, stdin: str) -> str:
    """HTML fragment for the HTMX sandbox/run endpoints."""
    return ('<pre class="codeblock" style="margin-top:8px">'
            + html.escape(run_source(code, stdin)) + "</pre>")
