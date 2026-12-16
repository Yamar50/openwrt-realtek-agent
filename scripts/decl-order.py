#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Order of local variables in the C functions a series touches (checkpatch does not look at it).

For every function whose declarations the series changes: are the lines sorted longest first, and are uninitialised variables
of one type on one line? "depends" marks a block in which one line uses a variable declared before it: there the order may
have to stay, or the assignment moves out of the declaration.
Usage: python3 decl-order.py <repo> <base> <head>
"""
import re
import subprocess
import sys

repo, base, head = sys.argv[1:4]


def git(*a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, encoding="utf-8", check=True).stdout


DECL = re.compile(r"^\t(?!return|goto|if|else|for|while|switch|case|break|continue|guard|scoped_guard)"
                  r"((?:const |static |unsigned |struct |enum |long )*[A-Za-z_][\w]*)\s+\**[A-Za-z_][\w]*(\[[^\]]*\])?\s*(=|,|;)")
found = 0
for f in git("diff", "--name-only", base, head).split():
    if not f.endswith((".c", ".h")):
        continue
    new = set()
    z = 0
    for l in git("diff", "-U0", base, head, "--", f).split("\n"):
        m = re.match(r"^@@ -\S+ \+(\d+)", l)
        if m:
            z = int(m[1])
        elif l.startswith("+") and not l.startswith("+++"):
            new.add(z)
            z += 1
    L = git("show", "%s:%s" % (head, f)).split("\n")
    i = 0
    while i < len(L):
        if L[i] != "{":
            i += 1
            continue
        name = next((L[k] for k in range(i - 1, max(i - 8, -1), -1) if re.match(r"^[a-z]", L[k])), "?")
        j, block = i + 1, []
        while j < len(L) and L[j].strip() and (DECL.match(L[j]) or (block and L[j].startswith("\t\t"))):
            if DECL.match(L[j]):
                block.append([j, L[j]])
            else:
                block[-1][1] += "\n" + L[j]
            j += 1
        if block and any(n + 1 in new for n, _ in block):
            length = [len(t.split("\n")[0].expandtabs(8)) for _, t in block]
            names = []
            depends = False
            for _, t in block:
                left, _, right = t.partition("=")
                depends |= any(re.search(r"\b%s\b" % re.escape(v), right) for v in names)
                names += re.findall(r"\b([a-z_]\w*)\s*(?:\[|=|,|;|$)", left)
            wrong = [k for k in range(1, len(length)) if length[k] > length[k - 1]]
            types = [re.match(r"^\t((?:const |unsigned |struct |enum )*\w+) +[^*=]*;$", t.split("\n")[0]) for _, t in block]
            types = [m[1] for m in types if m]
            twice = sorted({t for t in types if types.count(t) > 1})
            if wrong or twice:
                found += 1
                print("%s:%d %s%s" % (f.split("/")[-1], block[0][0] + 1, name.strip()[:70], "  (depends)" if depends else ""))
                for n, t in block:
                    print("   %s %s" % ("+" if n + 1 in new else " ", t.split("\n")[0].strip()))
                if twice:
                    print("   same type more than once:", ", ".join(twice))
        i = j
print("found:", found)
