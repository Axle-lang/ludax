#!/usr/bin/env python3
"""Generates doc/modules/*.md from the header of every file under src/.

A file starts with `// name - one line` and a paragraph on what it owns; that header is the single source of what a module
does, so the module pages are generated from it and never edited by hand. What is written by hand is in the two tables
below: what each sub-area is for, and which handbook chapters and glossary go with it.

    python tools/gen_module_docs.py            write doc/modules
    python tools/gen_module_docs.py --list     print the sub-areas and their file counts
    python tools/gen_module_docs.py --check    exit 1 if doc/modules is out of date

A sub-area missing from SUBAREAS, or a file without the standard header, is an error: the page cannot be written without it.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
OUT = os.path.join(ROOT, "doc", "modules")

# (title, layer, purpose) of each top-level area; the purpose is the row of doc/guide/architecture.md.
AREAS = ["core", "data", "world", "sim", "render", "runtime"]

# What each sub-area is for, in one or two sentences. Key: path under src/.
SUBAREAS = {}

# Where to read more, per path prefix (the longest prefix wins). Paths are relative to doc/.
LINKS = {}

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from module_docs_text import SUBAREAS, LINKS  # noqa: F811
except ImportError:
    pass

PROBLEMS = "handbook/problems/"


def summary(path):
    """The text after `name - ` of a file's header, the header's first paragraph joined into one line."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    if not lines[0].startswith("// "):
        raise SystemExit("no header: " + os.path.relpath(path, ROOT))
    parts = [lines[0][3:]]
    for line in lines[1:]:
        if line.strip() == "//" or not line.startswith("// "):
            break
        parts.append(line[3:])
    text = " ".join(parts)
    m = re.match(r"^(\S+) — (.*)$", text)
    if not m:
        raise SystemExit("header is not `// name - one line`: " + os.path.relpath(path, ROOT))
    return m.group(2).strip()


def first_sentence(text):
    """The first sentence of a header summary, for a table cell."""
    m = re.search(r"\.(\s|$)", text)
    cut = text[: m.end()].strip() if m else text
    return cut.replace("|", "\\|")


def collect():
    areas = {}
    for dirpath, dirnames, filenames in os.walk(SRC):
        dirnames.sort()
        for name in sorted(filenames):
            if not name.endswith(".axle") or dirpath == SRC:
                continue
            rel = os.path.relpath(dirpath, SRC).replace(os.sep, "/")
            top = rel.split("/")[0]
            areas.setdefault(top, {}).setdefault(rel, []).append(
                (name, summary(os.path.join(dirpath, name)))
            )
    return areas


def layer_rows():
    """The responsibility column of each directory in the architecture table."""
    out = {}
    with open(os.path.join(ROOT, "doc", "guide", "architecture.md"), encoding="utf-8") as f:
        for line in f:
            m = re.match(r"^\| (\d) \| ([^|]+) \| ([^|]+) \|", line)
            if m:
                for d in re.findall(r"`src/(\w+)`", m.group(2)):
                    out[d] = (m.group(1), m.group(3).strip())
    return out


def links_for(rel):
    best = ""
    for prefix in LINKS:
        if (rel == prefix or rel.startswith(prefix + "/")) and len(prefix) > len(best):
            best = prefix
    return LINKS.get(best, [])


def link_md(base, target, label):
    return "[" + label + "](" + os.path.relpath(os.path.join("doc", target), base).replace(os.sep, "/") + ")"


def page(top, subs, layers):
    layer, purpose = layers[top]
    n_files = sum(len(v) for v in subs.values())
    out = ["# `src/" + top + "`", ""]
    out.append("Layer " + layer + ". " + purpose[0].upper() + purpose[1:] + ".")
    out.append("")
    out.append(
        str(n_files) + " files in " + str(len(subs)) + " sub-area" + ("s" if len(subs) != 1 else "") + ". "
        "Generated from the file headers by `tools/gen_module_docs.py`: edit the header, not this page."
    )
    out.append("")
    top_links = links_for(top)
    if top_links:
        out.append("Read more: " + "; ".join(link_md("doc/modules", t, l) for l, t in top_links) + ".")
        out.append("")
    for rel in sorted(subs):
        files = subs[rel]
        label = rel if "/" in rel else rel + " (this directory)"
        out.append("## `src/" + rel + "`")
        out.append("")
        if rel not in SUBAREAS:
            raise SystemExit("sub-area without a description: " + rel)
        out.append(SUBAREAS[rel])
        out.append("")
        extra = [x for x in links_for(rel) if x not in top_links]
        if extra:
            out.append("Read more: " + "; ".join(link_md("doc/modules", t, l) for l, t in extra) + ".")
            out.append("")
        out.append("| File | What it does |")
        out.append("|---|---|")
        for name, text in files:
            out.append("| `" + name + "` | " + first_sentence(text) + " |")
        out.append("")
    return "\n".join(out)


def index(areas, layers):
    out = ["# Modules", "",
           "What each part of the engine is for. One page per area of `src/`, each with its sub-areas and, for every file, "
           "what it does. Pages are generated from the file headers (`tools/gen_module_docs.py`).", "",
           "The rules for where code goes are in [the architecture](../guide/architecture.md); how a mechanism works is in "
           "[the handbook](../handbook/README.md); to find the means for a need, read [the problems glossary]"
           "(../handbook/README.md#problems-glossary).", "",
           "| Layer | Area | Responsibility | Files |", "|---|---|---|---|"]
    for top in sorted(areas, key=lambda t: (layers[t][0], t)):
        n = sum(len(v) for v in areas[top].values())
        out.append("| " + layers[top][0] + " | [`src/" + top + "`](" + top + ".md) | " + layers[top][1] + " | " + str(n) + " |")
    out.append("")
    return "\n".join(out)


def main():
    areas = collect()
    layers = layer_rows()
    if "--list" in sys.argv:
        for top in sorted(areas):
            for rel in sorted(areas[top]):
                print(rel, len(areas[top][rel]))
        return 0
    pages = {top: page(top, areas[top], layers) for top in areas}
    pages["README"] = index(areas, layers)
    stale = False
    os.makedirs(OUT, exist_ok=True)
    for name, text in pages.items():
        path = os.path.join(OUT, name + ".md")
        text += "\n" if not text.endswith("\n") else ""
        old = open(path, encoding="utf-8", newline="").read().replace("\r\n", "\n") if os.path.exists(path) else None
        if "--check" in sys.argv:
            stale = stale or old != text
        elif old != text:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
