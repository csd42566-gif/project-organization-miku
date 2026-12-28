"""v5 门禁：一步完成的最低标准（docs/重构方案-v5.md 三条硬承诺）。

用法（任意目录）：
    <python> v5/tools/gates.py           # 全部检查
    <python> v5/tools/gates.py --quick   # 跳过单测

检查项：
  1. 编译：v5/ 下所有 .py 可编译
  2. 分层：core/ 禁 import tkinter 与 aetidy.ui；services/ 禁 import aetidy.ui
  3. 闭环：aetidy 模块依赖图不准有环（循环依赖 = 不绿）
  4. 单测：unittest discover v5/tests
"""

from __future__ import annotations

import ast
import compileall
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # v5/
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# ---------- 1. 编译 ----------

def check_compile() -> list[str]:
    if compileall.compile_dir(str(ROOT), quiet=2, force=True):
        return []
    return ["存在编译失败的 .py 文件"]


# ---------- 2. 分层 ----------

def _resolved(node: ast.ImportFrom, path: Path) -> str:
    """把 ImportFrom 解析成绝对模块名（支持相对导入跨包探测）。"""
    rel = path.relative_to(ROOT).with_suffix("")
    parts = list(rel.parts[:-1])  # 文件所在包，如 ("v5" 之下的 "aetidy", "core")
    if node.level:
        base = parts[: len(parts) - (node.level - 1)] if node.level > 1 else parts
    else:
        base = []
    mods = node.module.split(".") if node.module else []
    return ".".join(base + mods)


def _banned_import(path: Path, banned: tuple[str, ...]) -> str | None:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            full = _resolved(node, path)
            if full:
                names.append(full)
        for name in names:
            for ban in banned:
                if name == ban or name.startswith(ban + "."):
                    return f"import {name}"
    return None


def check_layers() -> list[str]:
    problems: list[str] = []
    rules = (
        (ROOT / "aetidy" / "core", ("tkinter", "_tkinter", "aetidy.ui"), "core"),
        (ROOT / "aetidy" / "services", ("aetidy.ui",), "services"),
    )
    for folder, banned, label in rules:
        if not folder.exists():
            continue
        for py in sorted(folder.rglob("*.py")):
            bad = _banned_import(py, banned)
            if bad:
                problems.append(f"{label}: {py.relative_to(ROOT)} -> {bad}")
    return problems


# ---------- 3. 闭环（循环依赖） ----------

def _module_id(path: Path) -> str:
    parts = list(path.relative_to(ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _internal_imports(path: Path) -> set[str]:
    mods: set[str] = set()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:
        return mods
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == "aetidy":
                    mods.add(a.name)
        elif isinstance(node, ast.ImportFrom):
            full = _resolved(node, path)
            if full.split(".")[0] == "aetidy":
                mods.add(full)
    return mods


def check_cycles() -> list[str]:
    graph: dict[str, set[str]] = {}
    pkg = ROOT / "aetidy"
    if not pkg.exists():
        return []
    for py in pkg.rglob("*.py"):
        graph[_module_id(py)] = _internal_imports(py)

    color: dict[str, int] = {}
    stack: list[str] = []
    cycles: list[str] = []

    def dfs(u: str) -> None:
        color[u] = 1
        stack.append(u)
        for v in sorted(graph.get(u, ())):
            if v not in graph:
                continue
            if color.get(v, 0) == 0:
                dfs(v)
            elif color[v] == 1:
                i = stack.index(v)
                cycles.append(" -> ".join(stack[i:] + [v]))
        stack.pop()
        color[u] = 2

    for m in sorted(graph):
        if color.get(m, 0) == 0:
            dfs(m)
    return cycles


# ---------- 4. 单测 ----------

def check_tests() -> tuple[int, str]:
    suite = unittest.defaultTestLoader.discover(start_dir=str(ROOT / "tests"))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    summary = f"run={result.testsRun} failures={len(result.failures)} errors={len(result.errors)}"
    return (0 if result.wasSuccessful() else 1), summary


def main() -> int:
    problems = check_compile() + check_layers()
    print("[1/4 编译 + 2/4 分层] " + ("通过" if not problems else "失败"))
    for p in problems:
        print("  - 违规:", p)
    cycles = check_cycles()
    print("[3/4 闭环(循环依赖)] " + ("通过" if not cycles else f"发现 {len(cycles)} 处环"))
    for c in cycles:
        print("  - 环:", c)
    code = 1 if (problems or cycles) else 0
    if "--quick" in sys.argv:
        print("[4/4 单测] --quick 跳过")
        return code
    print("[4/4 单测] ...")
    test_code, summary = check_tests()
    print("  ", summary)
    if test_code:
        code = 1
    print("门禁:", "全绿" if code == 0 else "未过")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
