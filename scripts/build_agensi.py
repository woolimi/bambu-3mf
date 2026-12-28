#!/usr/bin/env python3
"""The free edition of the skill for the Agensi marketplace, written into dist/agensi/.

A script of the package is one file: an agent there runs it alone, so what it imports from this repo is written into
it. Each file of agensi/ is an entry (make_3mf.py, review_3mf.py) or a module of one; an entry reaches the names of
templates/bambu3mf.py, templates/summary_page.py and scripts/review_3mf.py through the alias it imports them by, and the definitions it reaches,
and those these reach, are copied as they stand, comments and all. What it does not reach is left out.

    python3 scripts/build_agensi.py [--out dist/agensi]
"""
from __future__ import annotations

import argparse
import ast
import shutil
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "agensi"
#: each entry's modules by import name, in the order they go into it
ENTRIES = {
    "make_3mf.py": {"bambu3mf": ROOT / "templates/bambu3mf.py", "locate": SOURCE / "locate.py",
                    "review_3mf": ROOT / "scripts/review_3mf.py", "summary_page": ROOT / "templates/summary_page.py"},
    "review_3mf.py": {"bambu3mf": ROOT / "templates/bambu3mf.py", "locate": SOURCE / "locate.py",
                      "review_3mf": ROOT / "scripts/review_3mf.py"},
}
HEAD = """#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["numpy"]
# ///
"""


@dataclass
class Chunk:
    """A top-level statement with the comments over it."""
    text: str
    node: ast.stmt
    names: set[str]


def defined(node: ast.stmt) -> set[str]:
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        return {node.name}
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return {n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name)}
    return set()


def chunks(source: str) -> list[Chunk]:
    lines, out, last = source.splitlines(), [], 0
    for node in ast.parse(source).body:
        out.append(Chunk("\n".join(lines[last:node.end_lineno]).strip("\n"), node, defined(node)))
        last = node.end_lineno
    return out


def is_import(chunk: Chunk) -> bool:
    return isinstance(chunk.node, (ast.Import, ast.ImportFrom))


def is_docstring(chunk: Chunk) -> bool:
    return isinstance(chunk.node, ast.Expr) and isinstance(chunk.node.value, ast.Constant)


def aliases(parts: list[Chunk], modules: dict) -> dict[str, str]:
    """The name each module goes by in a file, to the module."""
    return {a.asname or a.name: a.name for c in parts if isinstance(c.node, ast.Import)
            for a in c.node.names if a.name in modules}


def reached(node: ast.AST, known: dict[str, str]) -> tuple[set[str], set[tuple[str, str]]]:
    """What a statement may reach: names of its own file, and (module, name) pairs through an alias."""
    names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
    return names, {(known[n.value.id], n.attr) for n in ast.walk(node)
                   if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in known}


def import_lines(imports: dict[str, str]) -> str:
    """Single-name import statements, those from one module in one line."""
    out: dict[str, list[str]] = {}
    for line in sorted(imports.values()):
        source, _, name = line.partition(" import ")
        out.setdefault(source, []).append(name)
    return "\n".join(f"{source} import {', '.join(names)}" if names != [""] else source
                     for source, names in sorted(out.items(), key=lambda i: (i[0].startswith("from"), i[0])))


def bundle(entry: Path, modules: dict[str, Path]) -> str:
    """The entry with what it reaches of its modules, as one file."""
    parsed = {name: chunks(path.read_text(encoding="utf-8")) for name, path in modules.items()}
    own = chunks(entry.read_text(encoding="utf-8"))
    owner = {(name, n): c for name, parts in parsed.items() for c in parts for n in c.names}
    body = [c for c in own if not is_import(c) and not is_docstring(c)]
    known = {None: aliases(own, modules), **{name: aliases(parts, modules) for name, parts in parsed.items()}}
    taken: list[Chunk] = []
    imports: dict[str, str] = {}
    todo: list[tuple[str | None, Chunk]] = [(None, c) for c in body]
    while todo:
        module, chunk = todo.pop()
        names, pairs = reached(chunk.node, known[module])
        for c in own if module is None else parsed[module]:
            for a in c.node.names if is_import(c) else []:
                bound = a.asname or a.name.split(".")[0]
                if bound in names and a.name not in ("numpy", *modules):
                    single = (ast.ImportFrom(c.node.module, [a], 0) if isinstance(c.node, ast.ImportFrom)
                              else ast.Import([a]))
                    if imports.setdefault(bound, ast.unparse(single)) != ast.unparse(single):
                        raise SystemExit(f"{entry.name}: {bound} is two imports")
        for pair in pairs | {(module, n) for n in names if (module, n) in owner}:
            if pair not in owner:
                raise SystemExit(f"{entry.name}: {'.'.join(pair)} is not defined in {modules[pair[0]]}")
            if owner[pair] not in taken:
                taken.append(owner[pair])
                todo.append((pair[0], owner[pair]))
    first = chunks((SOURCE / "first.py").read_text(encoding="utf-8"))
    for c in first:
        for a in c.node.names if is_import(c) else []:
            imports[a.asname or a.name] = (f"from {c.node.module} " if isinstance(c.node, ast.ImportFrom) else "") + f"import {a.name}"
    names_as = sorted({alias for table in known.values() for alias in table})
    seen = [*names_as, *imports]
    for chunk in body + taken:
        for name in chunk.names:
            if name in seen:
                raise SystemExit(f"{entry.name}: {name} is defined twice in what goes into it")
            seen.append(name)
    sections = [HEAD + next(c.text for c in own if is_docstring(c)), "from __future__ import annotations",
                import_lines(imports), "\n".join(c.text for c in first if not is_docstring(c) and not is_import(c)),
                f"# the parts below call each other by these names, and all are in this file\n"
                f"{' = '.join(names_as)} = sys.modules[__name__]"]
    for name, parts in parsed.items():
        sections.append(f"# ---- {name} ----")
        sections += [c.text for c in parts if c in taken]
    sections.append(f"# ---- {entry.name} ----")
    sections += [c.text for c in body]
    return "\n\n".join(sections) + "\n"


def measured(text: str) -> tuple[int, int]:
    """A script's bytes, and those of its logic: without comments, docstrings and tables of data."""
    tree = ast.parse(text)
    data = [c for c in tree.body if isinstance(c, ast.Assign)
            and not any(isinstance(n, (ast.FunctionDef, ast.Lambda)) for n in ast.walk(c)) and c.end_lineno > c.lineno]
    tree.body = [c for c in tree.body if c not in data]
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and ast.get_docstring(node) is not None:
            node.body = node.body[1:] or [ast.Pass()]
    return len(text.encode()), len(ast.unparse(tree).encode())


def build(out: Path) -> None:
    """The package and its listing in `out`, over files of the same names."""
    texts = {name: bundle(SOURCE / name, modules) for name, modules in ENTRIES.items()}
    out.mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        (out / name).write_text(text, encoding="utf-8")
    for name in ("SKILL.md", "LISTING.md"):
        shutil.copyfile(SOURCE / name, out / name)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "dist/agensi")
    a = ap.parse_args()
    build(a.out)
    for name in ENTRIES:
        whole, logic = measured((a.out / name).read_text(encoding="utf-8"))
        print(f"{name}: {whole / 1000:.1f} KB, its logic {logic / 1000:.1f} KB")
    print(f"SKILL.md: {(a.out / 'SKILL.md').stat().st_size / 1000:.1f} KB")


if __name__ == "__main__":
    main()
