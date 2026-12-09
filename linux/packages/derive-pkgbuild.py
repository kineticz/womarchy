#!/usr/bin/env python3
"""Derive a Womarchy PKGBUILD from a distribution recipe: same package name(s),
our patches added to source[] and applied after the distribution's prepare().

usage: derive-pkgbuild.py <arch PKGBUILD> <out PKGBUILD> <patch-dir-in-srcdir> [--rel N] [--require DEP] [--only NAME...] -- <patch files...>
  <patch-dir-in-srcdir>: directory (relative to $srcdir) to `cd` into before applying patches
  --rel N: Womarchy revision, replaces the fractional part of pkgrel (default 1)
  --provide NAME: add a virtual package to provides
  --depend NAME: add a virtual package to depends
  --only NAME: keep only these split packages (drops the other package_* functions)
  --require DEP: replace an existing runtime package dependency with a versioned one (repeatable)
"""
import re
import sys

args = sys.argv[1:]
src, dst, workdir = args[0], args[1], args[2]
rest = args[3:]
rel = "1"
if "--rel" in rest:
    i = rest.index("--rel")
    rel = rest[i + 1]
    rest = rest[:i] + rest[i + 2:]
requires = []
while "--require" in rest:
    i = rest.index("--require")
    requires.append(rest[i + 1])
    rest = rest[:i] + rest[i + 2:]
only = []
if "--only" in rest:
    i = rest.index("--only")
    j = rest.index("--")
    only = rest[i + 1:j]
    rest = rest[:i] + rest[j:]
virtual = {}
for flag, array in (("--provide", "provides"), ("--depend", "depends")):
    if flag in rest:
        i = rest.index(flag)
        virtual[array] = rest[i + 1]
        if not re.fullmatch(r"[\w.-]+", virtual[array]):
            sys.exit("invalid virtual package name")
        rest = rest[:i] + rest[i + 2:]
patches = [p.split("/")[-1] for p in rest[rest.index("--") + 1:]]

s = open(src, encoding="utf-8").read()
release = re.search(r"^pkgrel=(\d+)(?:\.(\d+))?$", s, re.M)
if not release or not rel.isdecimal() or int(rel) <= int(release.group(2) or 0):
    sys.exit("expected a numeric pkgrel and a higher Womarchy revision")
s = s[:release.start()] + f"pkgrel={release.group(1)}.{rel}" + s[release.end():]
for array, name in virtual.items():
    s, count = re.subn(rf"(?m)^{array}=\(", lambda m: m.group() + f"'{name}' ", s)
    if count != 1:
        sys.exit(f"expected one {array} array")

for requirement in requires:
    match = re.fullmatch(r"([\w+@.-]+)(?:>=|<=|=|>|<)[\w+.:~-]+", requirement)
    if not match:
        sys.exit(f"invalid versioned dependency: {requirement}")
    name = match.group(1)
    depends = re.search(r"^depends=\((.*?)\)", s, flags=re.S | re.M)
    if not depends:
        sys.exit("expected runtime depends array")
    # Match either a bare package or Omarchy's quoted versioned dependency, not a library or comment.
    token = re.escape(name)
    body, count = re.subn(rf"(?m)^([ \t]*)(?:{token}|'{token}(?:>=|<=|=|>|<)[\w.:~+-]+')(?=\s|$)",
                         lambda m: m.group(1) + "'" + requirement + "'",
                         depends.group(1))
    if count != 1:
        sys.exit(f"expected one runtime dependency for {name}, found {count}")
    s = s[:depends.start(1)] + body + s[depends.end(1):]

if only:
    if re.search(r"^pkgname=\(", s, flags=re.M):
        s = re.sub(r"^pkgname=\((.*?)\)", "pkgname=(" + " ".join(only) + ")", s, count=1, flags=re.S | re.M)
    for fn in re.findall(r"^package_([\w-]+)\(\)", s, flags=re.M):
        if fn not in only:
            s = re.sub(rf"\npackage_{re.escape(fn)}\(\) \{{.*?\n\}}\n", "\n", s, count=1, flags=re.S)

s = re.sub(r"^source=\(", "source=(" + " ".join(patches) + "\n        ", s, count=1, flags=re.M)
for arr in ("sha256sums", "b2sums", "sha512sums"):
    s = re.sub(rf"^{arr}=\(", lambda m: m.group(0) + " ".join(["'SKIP'"] * len(patches)) + "\n  ", s, count=1, flags=re.M)

apply = "\n".join([f'\tpatch -d "{workdir}" -Np1 --fuzz=0 -i "$srcdir/{p}"' for p in patches])
if re.search(r"^prepare\(\) \{", s, flags=re.M):
    # run after upstream's prepare (which may create symlinks/dirs our workdir relies on)
    s = re.sub(r"(^prepare\(\) \{.*?)(\n\}\n)", lambda m: m.group(1) + "\n\tcd \"$srcdir\"\n" + apply + m.group(2), s, count=1, flags=re.S | re.M)
else:
    s = re.sub(r"^build\(\) \{", "prepare() {\n\tcd \"$srcdir\"\n" + apply + "\n}\n\nbuild() {", s, count=1, flags=re.M)

s = "# womarchy: generated from the distribution PKGBUILD by derive-pkgbuild.py — do not edit by hand\n" + s
open(dst, "w", encoding="utf-8", newline="\n").write(s)
print(f"wrote {dst} (patches: {patches}{', only ' + ' '.join(only) if only else ''})")
