"""Static file-relationship extractor behind docs/file-graph.html.

Run through build.py, which executes this repository's config.py. The config
builds a Repo, adds edges (automatic helpers plus hand-mapped ones), and calls
render(). Analysis is regex based: it over-approximates names and misses
dynamic dispatch. Standard library only.
"""
import json, os, re, fnmatch, html
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
# Repository root: set by build.py, else two levels above tools/file-graph/.
ROOT = os.environ.get("FILE_GRAPH_ROOT") or os.path.abspath(os.path.join(HERE, "..", ".."))

LANG = {".py": "py", ".js": "js", ".mjs": "js", ".cjs": "js", ".jsx": "js",
        ".ts": "ts", ".tsx": "ts", ".mts": "ts", ".go": "go", ".sh": "sh",
        ".java": "java", ".swift": "swift", ".kt": "kt", ".html": "html",
        ".sql": "sql", ".service": "unit", ".timer": "unit", ".css": "css",
        ".yml": "yaml", ".yaml": "yaml", ".ps1": "ps1", ".toml": "toml"}

STOP = set("""self this that main init test none true false null undefined name value data
result error type list dict json path file text args kwargs config index items key keys
default return import export async await function class const static public private string
number object value values info state start stop close open read write update create delete
handle handler run setup build parse format load save print emit next done get set has add
remove options option params param event events props render style label title content""".split())

DEF_RE = {
    "py": [r"^(\s*)(?:async\s+)?def\s+(\w+)", r"^(\s*)class\s+(\w+)"],
    "js": [r"^(\s*)(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(\w+)",
           r"^(\s*)(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>",
           r"^(\s*)(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?function",
           r"^(\s*)(?:export\s+)?(?:default\s+)?class\s+(\w+)",
           r"^(\s{2,})(?:async\s+)?(?!if\b|for\b|while\b|switch\b|catch\b|return\b)(\w+)\s*\([^)]*\)\s*\{"],
    "go": [r"^()func\s+(?:\([^)]*\)\s*)?(\w+)", r"^()type\s+(\w+)"],
    "sh": [r"^()(?:function\s+)?(\w+)\s*\(\)\s*\{"],
    "java": [r"^(\s*)(?:public|private|protected|static|final|abstract|synchronized|\s)+[\w<>\[\],\s]+\s+(\w+)\s*\([^;]*$",
             r"^(\s*)(?:public\s+|final\s+|abstract\s+)*(?:class|interface|enum)\s+(\w+)"],
    "swift": [r"^(\s*)(?:@\w+\s+)*(?:public\s+|private\s+|fileprivate\s+|static\s+|override\s+|final\s+)*func\s+(\w+)",
              r"^(\s*)(?:public\s+|final\s+)*(?:class|struct|enum|protocol)\s+(\w+)"],
    "kt": [r"^(\s*)(?:\w+\s+)*fun\s+(\w+)", r"^(\s*)(?:\w+\s+)*class\s+(\w+)"],
    "ps1": [r"^()function\s+([\w-]+)"],
}
DEF_RE["ts"] = DEF_RE["js"] + [r"^()(?:export\s+)?(?:interface|type|enum)\s+(\w+)"]
TOP_CONST = {"py": r"^([A-Z][A-Z0-9_]{3,})\s*=", "js": r"^(?:export\s+)?const\s+([A-Z][A-Z0-9_]{3,})\s*=",
             "ts": r"^(?:export\s+)?const\s+([A-Z][A-Z0-9_]{3,})\s*[:=]", "go": r"^\s*([A-Z]\w{3,})\s*(?:=|\s\w)"}
TOP = "(최상위 코드)"


def strip_comments(src, lang):
    if lang in ("py", "sh", "yaml", "toml", "unit"):
        return re.sub(r"(?m)#.*$", "", src)
    if lang in ("js", "ts", "go", "java", "swift", "kt", "css"):
        src = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group().count("\n"), src, flags=re.S)
        return re.sub(r"(?m)(^|[^:\"'])//.*$", r"\1", src)
    if lang == "sql":
        return re.sub(r"(?m)--.*$", "", src)
    return src


class Repo:
    def __init__(self, root=None, include=("*",), exclude=(), ctx=None):
        root = root or ROOT
        self.root = root
        self.files = []
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d not in (".git", "node_modules", "__pycache__", ".venv", "dist", "build")]
            if os.path.relpath(dp, root).replace(os.sep, "/") in ("tools/file-graph",):
                dn[:] = []; continue
            for f in fn:
                p = os.path.relpath(os.path.join(dp, f), root).replace(os.sep, "/")
                if any(fnmatch.fnmatch(p, g) for g in include) and not any(fnmatch.fnmatch(p, g) for g in exclude):
                    self.files.append(p)
        self.files.sort()
        self.src, self.lang, self.code = {}, {}, {}
        for p in self.files:
            ext = os.path.splitext(p)[1].lower()
            self.lang[p] = LANG.get(ext, "other")
            try:
                self.src[p] = open(os.path.join(root, p), encoding="utf-8", errors="replace").read()
            except OSError:
                self.src[p] = ""
            self.code[p] = strip_comments(self.src[p], self.lang[p])
        self.ctx = ctx or (lambda p: p.split("/")[0] if "/" in p else "root")
        self.edges = {}
        self.via = []
        self._rng = {}
        self._defs()

    # ---------- definitions ----------
    def _defs(self):
        self.defs = defaultdict(list)       # file -> [(line, name, indent)]
        self.owner = defaultdict(set)       # name -> files that define it
        for p in self.files:
            lang = self.lang[p]
            pats = DEF_RE.get(lang, [])
            for i, line in enumerate(self.code[p].split("\n"), 1):
                for pat in pats:
                    m = re.match(pat, line)
                    if m and m.group(2) not in STOP and not m.group(2).startswith("__"):
                        self.defs[p].append((i, m.group(2), len(m.group(1))))
                        self.owner[m.group(2)].add(p)
                        break
                tc = TOP_CONST.get(lang)
                if tc:
                    m = re.match(tc, line)
                    if m:
                        self.owner[m.group(1)].add(p)
                        self.defs[p].append((i, m.group(1), 99))  # constant: not an enclosing scope

    def _ranges(self, p):
        if p in self._rng:
            return self._rng[p]
        lines = self.code[p].split("\n")
        out = []
        for (l, n, ind) in self.defs[p]:
            if ind >= 99:
                continue
            end = l
            if self.lang[p] == "py":
                for j in range(l, len(lines)):
                    t = lines[j]
                    if t.strip() and len(t) - len(t.lstrip()) <= ind and not t.lstrip().startswith((")", "]")):
                        break
                    end = j + 1
            else:
                depth, opened = 0, False
                for j in range(l - 1, min(len(lines), l + 3000)):
                    t = re.sub(r"(\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`[^`]*`)", "", lines[j])
                    depth += t.count("{") - t.count("}")
                    if "{" in t:
                        opened = True
                    end = j + 1
                    if opened and depth <= 0:
                        break
                    if not opened and j > l + 2:
                        end = l
                        break
            out.append((l, end, n))
        self._rng[p] = out
        return out

    def enclosing(self, p, line):
        best, span = TOP, 10**9
        for (a, b, n) in self._ranges(p):
            if a <= line <= b and b - a < span:
                best, span = n, b - a
        return best

    def fid(self, p, name):
        return f"{p}#{name}"

    # ---------- edges ----------
    def edge(self, a, b, kind, label=""):
        if a == b or a not in self.src or b not in self.src:
            return
        self.edges[(a, b, kind, label)] = 1

    def resolve(self, frm, target, exts=("", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx", ".py", "/index.ts", "/index.tsx", "/index.js", "/index.mjs"), aliases=None):
        cands = []
        if aliases:
            for a, rep in aliases.items():
                if target.startswith(a):
                    cands.append(rep + target[len(a):])
        if target.startswith("."):
            cands.append(os.path.normpath(os.path.join(os.path.dirname(frm), target)).replace(os.sep, "/"))
        elif target.startswith("/"):
            cands.append(target.lstrip("/"))
        else:
            cands.append(os.path.normpath(os.path.join(os.path.dirname(frm), target)).replace(os.sep, "/"))
        for c in cands:
            for e in exts:
                q = c + e
                if q.endswith(".js") and q[:-3] + ".ts" in self.src:  # TS ESM style imports
                    return q[:-3] + ".ts"
                if q in self.src:
                    return q
        return None

    def js_imports(self, aliases=None):
        rx = re.compile(r"""(?:import\s[^'"]*?from\s*|import\s*\(\s*|import\s+|require\s*\(\s*|export\s[^'"]*?from\s*|new\s+Worker\s*\(\s*(?:new\s+URL\s*\(\s*)?)['"]([^'"]+)['"]""")
        for p in self.files:
            if self.lang[p] not in ("js", "ts"):
                continue
            for m in rx.finditer(self.code[p]):
                t = self.resolve(p, m.group(1), aliases=aliases)
                if t:
                    self.edge(p, t, "load", "import")

    def html_scripts(self):
        rx = re.compile(r"""<(?:script[^>]*\ssrc|link[^>]*\shref)\s*=\s*['"]([^'"?#]+)""", re.I)
        for p in self.files:
            if self.lang[p] != "html":
                continue
            for m in rx.finditer(self.src[p]):
                t = self.resolve(p, m.group(1), exts=("",))
                if t:
                    self.edge(p, t, "load", "<script>" if t.endswith(("js", "mjs")) else "<link>")

    def py_imports(self, roots=("",)):
        mods = {}
        for p in self.files:
            if self.lang[p] != "py":
                continue
            for r in roots:
                if r and not p.startswith(r + "/"):
                    continue
                rel = p[len(r) + 1:] if r else p
                m = rel[:-3].replace("/", ".")
                if m.endswith(".__init__"):
                    m = m[:-9]
                mods[m] = p
        self.pymods = mods
        for p in self.files:
            if self.lang[p] != "py":
                continue
            pkg = None
            for r in roots:
                if not r or p.startswith(r + "/"):
                    rel = p[len(r) + 1:] if r else p
                    pkg = rel[:-3].replace("/", ".").rsplit(".", 1)[0] if "." in rel[:-3].replace("/", ".") else ""
                    if p.endswith("__init__.py"):
                        pkg = rel[:-12].replace("/", ".")
                    break
            for m in re.finditer(r"(?m)^\s*from\s+(\.*)([\w.]*)\s+import\s+([^\n(]+|\([^)]*\))", self.code[p]):
                dots, mod, names = m.groups()
                if dots:
                    base = (pkg or "").split(".") if pkg else []
                    base = base[:len(base) - (len(dots) - 1)] if len(dots) > 1 else base
                    full = ".".join([x for x in base + ([mod] if mod else []) if x])
                else:
                    full = mod
                hit = False
                for n in re.findall(r"\w+", names):
                    if f"{full}.{n}" in mods:
                        self.edge(p, mods[f"{full}.{n}"], "load", "import"); hit = True
                if full in mods and (not hit or True):
                    self.edge(p, mods[full], "load", "import")
            for m in re.finditer(r"(?m)^\s*import\s+([\w., ]+)", self.code[p]):
                for mod in re.findall(r"[\w.]+", m.group(1)):
                    if mod in mods:
                        self.edge(p, mods[mod], "load", "import")

    def sh_sources(self):
        for p in self.files:
            if self.lang[p] != "sh":
                continue
            for m in re.finditer(r"(?m)^\s*(?:source|\.)\s+(.+)$", self.code[p]):
                ts = re.findall(r"([\w.-]+(?:/[\w.-]+)*\.(?:sh|bash|env))", m.group(1))
                if not ts:
                    continue
                t = ts[-1]
                q = self.resolve(p, t, exts=("",)) or self.resolve(p, "./" + os.path.basename(t), exts=("",))
                if q:
                    self.edge(p, q, "load", "source")

    def mentions(self, kind="load", label="실행", pattern=None, langs=None, targets=None):
        """Edge when a file's text mentions another file by basename (scripts, units, configs)."""
        targets = targets or self.files
        names = defaultdict(list)
        for t in targets:
            names[os.path.basename(t)].append(t)
        for p in self.files:
            if langs and self.lang[p] not in langs:
                continue
            for base, ts in names.items():
                if len(ts) != 1 or ts[0] == p:
                    continue
                if re.search(r"(?<![\w.-])" + re.escape(base) + r"(?![\w-])", self.code[p]):
                    self.edge(p, ts[0], kind, label)

    # ---------- shared names / calls ----------
    def shared(self, visible=None, label_fn=None, min_len=4):
        """For each load edge (or visible(a,b)), find names a uses that b defines."""
        self.calls = set()
        loads = defaultdict(set)
        for (a, b, k, l) in list(self.edges):
            if k == "load":
                loads[a].add(b)
        for a in self.files:
            lang = self.lang[a]
            if lang not in DEF_RE and lang != "html":
                continue
            targets = set(loads[a])
            if visible:
                targets |= {b for b in self.files if b != a and visible(a, b)}
            if not targets:
                continue
            lines = self.code[a].split("\n")
            own = {n for (_, n, _) in self.defs[a]}
            for b in sorted(targets):
                names = {n for (_, n, ind) in self.defs[b] if len(n) >= min_len and n not in own and n.lower() not in STOP}
                if not names:
                    continue
                rx = re.compile(r"(?<![\w$])(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")(?![\w$])")
                used = set()
                for i, line in enumerate(lines, 1):
                    if re.match(r"\s*(from\s|import\s)", line):
                        continue
                    for m in rx.finditer(line):
                        n = m.group(1)
                        used.add(n)
                        bdef = [x for x in self.defs[b] if x[1] == n]
                        if bdef and bdef[0][2] < 99:
                            self.calls.add((self.fid(a, self.enclosing(a, i)), self.fid(b, n)))
                if used:
                    lab = label_fn(a, b, used) if label_fn else ", ".join(sorted(used)[:3]) + (" 외" if len(used) > 3 else "")
                    self.edge(a, b, "shared", lab)

    # ---------- messages / storage helpers ----------
    def find_line(self, p, pattern):
        for i, line in enumerate(self.src[p].split("\n"), 1):
            if re.search(pattern, line):
                return i
        return None

    def via_add(self, kind, label, a, a_pat, b, b_pat, note=""):
        """Add an edge a->b of kind/label and record the sender/receiver functions found by pattern."""
        if a not in self.src or b not in self.src:
            print(f"file-graph: skipped {kind} {label!r}: {a if a not in self.src else b} is not in the analyzed files")
            return
        la, lb = self.find_line(a, a_pat) if a_pat else None, self.find_line(b, b_pat) if b_pat else None
        fa = self.enclosing(a, la) if la else TOP
        fb = self.enclosing(b, lb) if lb else TOP
        self.edge(a, b, kind, label)
        self.via.append([kind, label, self.fid(a, fa), self.fid(b, fb), note])

    # ---------- output ----------
    def data(self, title, summary, contexts, findings, method, drop_isolated=True):
        used = {x for (a, b, k, l) in self.edges for x in (a, b)}
        nodes = [p for p in self.files if (p in used or not drop_isolated)]
        ctxset = []
        for p in nodes:
            c = self.ctx(p)
            if c not in ctxset:
                ctxset.append(c)
        order = [c for c in contexts if c in ctxset] + [c for c in ctxset if c not in contexts]
        pal = ["#7fb2ee", "#f6a96b", "#8fd19e", "#c3a6ec", "#f0cf6a", "#f19aa8", "#6fd3d0", "#c9ced3", "#e6a0d8", "#b3c77a", "#e8b27c", "#9fb0ff"]
        colors = {c: contexts.get(c) or pal[i % len(pal)] for i, c in enumerate(order)}
        funcs = []
        nodeset = set(nodes)
        fids = set()
        for p in nodes:
            seen = set()
            for (l, n, ind) in self.defs[p]:
                if ind < 99 and n not in seen:
                    seen.add(n); funcs.append({"id": self.fid(p, n), "file": p, "name": n, "line": l})
            funcs.append({"id": self.fid(p, TOP), "file": p, "name": TOP, "line": 0})
        fids = {f["id"] for f in funcs}
        calls = sorted([[a, b] for (a, b) in getattr(self, "calls", set()) if a in fids and b in fids])
        via = [v for v in sorted(self.via, key=lambda v: (v[0], v[1], v[2], v[3])) if v[2].split("#")[0] in nodeset and v[3].split("#")[0] in nodeset]
        return {
            "title": title, "summary": summary,
            "contexts": [{"id": c, "color": colors[c]} for c in order],
            "nodes": [{"id": p, "ctx": self.ctx(p), "lines": self.src[p].count("\n") + 1} for p in nodes],
            "edges": [{"source": a, "target": b, "kind": k, "label": l} for (a, b, k, l) in sorted(self.edges)],
            "funcs": funcs, "calls": calls, "via": via,
            "findings": findings, "method": method,
        }


def render(data, out=None, viewer=os.path.join(HERE, "viewer.html")):
    out = out or os.path.join(ROOT, "docs", "file-graph.html")
    page = open(viewer, encoding="utf-8").read()
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = page.replace("__DATA__", js).replace("__TITLE__", html.escape(data["title"]))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write(page)
    return out


def stats(data):
    from collections import Counter
    c = Counter(e["kind"] for e in data["edges"])
    return f'{len(data["nodes"])} nodes, {len(data["edges"])} edges {dict(c)}, {len(data["calls"])} calls, {len(data["via"])} via'


def _consts(repo):
    """file -> {CONST: value}; module-level only (no indentation), so enum members are skipped."""
    per = {}
    for p in repo.files:
        m = {}
        for name, val in re.findall(r'(?m)^([A-Z][A-Z0-9_]+)\s*(?::\s*\w+\s*)?=\s*["\']([\w.:/-]+)["\']', repo.code[p]):
            m.setdefault(name, val)
        for lhs, rhs in re.findall(r'(?m)^([A-Z][A-Z0-9_]*(?:\s*,\s*[A-Z][A-Z0-9_]*)+)\s*=\s*(.+)$', repo.code[p]):
            names = [x.strip() for x in lhs.split(",")]
            vals = re.findall(r'["\']([\w.:/-]+)["\']', rhs)
            if len(names) == len(vals):
                for n, v in zip(names, vals):
                    m.setdefault(n, v)
        per[p] = m
    return per


def _resolve_const(repo, per, p, g):
    if g in per.get(p, {}):
        return per[p][g]
    for (a, b, k, l) in repo.edges:
        if a == p and k == "load" and g in per.get(b, {}):
            return per[b][g]
    for q, m in per.items():
        if g in m:
            return m[g]
    return None


def storage_tokens(repo, write_rxs, read_rxs, label="{}", note="", same_file=False):
    """Storage edges writer->reader for named resources (tables, measurements, keys).
    Each regex's group(1) is a literal name or an UPPER_CASE constant name."""
    consts = _consts(repo)
    def scan(rxs):
        out = defaultdict(list)
        for p in repo.files:
            for i, line in enumerate(repo.code[p].split("\n"), 1):
                for rx in rxs:
                    for m in re.finditer(rx, line):
                        for g in m.groups():
                            if not g:
                                continue
                            g = g.strip("\"'{}")
                            if g.isupper() or "_" in g and g.upper() == g:
                                name = _resolve_const(repo, consts, p, g)
                                if not name:
                                    continue
                            elif not re.fullmatch(r"[a-z][a-z0-9_]*", g) or g in ("measurement", "name", "table"):
                                continue
                            else:
                                name = g
                            out[name].append((p, i))
        return out
    W, R = scan(write_rxs), scan(read_rxs)
    names = []
    for name in sorted(set(W) & set(R)):
        seen = set()
        for (wp, wl) in W[name]:
            for (rp, rl) in R[name]:
                if (wp == rp and not same_file) or (wp, rp) in seen:
                    continue
                seen.add((wp, rp))
                lab = label.format(name)
                repo.edge(wp, rp, "storage", lab)
                repo.via.append(["storage", lab, repo.fid(wp, repo.enclosing(wp, wl)), repo.fid(rp, repo.enclosing(rp, rl)), note])
        names.append(name)
    return {"written_only": sorted(set(W) - set(R)), "read_only": sorted(set(R) - set(W)), "both": names}


def go_packages(repo, module):
    """Load edges from Go files to the package files they import, plus same-package visibility."""
    pkgs = defaultdict(list)
    for p in repo.files:
        if repo.lang[p] == "go":
            pkgs[os.path.dirname(p)].append(p)
    imports = defaultdict(set)
    for p in repo.files:
        if repo.lang[p] != "go":
            continue
        for blk in re.findall(r'(?s)import\s*\((.*?)\)|import\s+("[^"]+")', repo.src[p]):
            for path in re.findall(r'"([^"]+)"', blk[0] or blk[1]):
                if path.startswith(module + "/"):
                    d = path[len(module) + 1:]
                    if d in pkgs:
                        imports[p].add(d)
    def visible(a, b):
        if repo.lang.get(a) != "go" or repo.lang.get(b) != "go":
            return False
        db = os.path.dirname(b)
        return db == os.path.dirname(a) or db in imports[a]
    def label(a, b, used):
        db = os.path.dirname(b)
        pre = "" if db == os.path.dirname(a) else f"{db.split('/')[-1]}: "
        u = sorted(used)
        return pre + ", ".join(u[:3]) + (" 외" if len(u) > 3 else "")
    return pkgs, imports, visible, label
