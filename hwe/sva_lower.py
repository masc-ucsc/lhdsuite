"""Keep a design's concurrent assertions in a form lhd formal reads.

keep_sva(text): every `translate_off .. translate_on` region keeps only its
concurrent assertions (with the generate for/if blocks around them, `ifdef
lines, declarations, functions and property/sequence definitions); simulation-only code
(initial/final/always blocks, instances, immediate asserts, prints) is dropped.
lower(text): `A |=> B` and `A |-> ##1 B` become a flop q <= A and `q |-> B`;
A |-> B |-> C becomes (A && B) |-> C; $isunknown(x) becomes 1'b0 (two-valued
model); assume property inside a module becomes assert property (an
assumption on internal signals is checked, not trusted); other sequences (##N, [*n], [->n], [=n]) are dropped and counted.
"""
import re

REGION = re.compile(r"//\s*(?:synopsys|pragma|synthesis)\s+translate_off.*?//\s*(?:synopsys|pragma|synthesis)\s+translate_on[^\n]*", re.S)
OPEN = {"begin": "end", "property": "endproperty", "sequence": "endsequence", "function": "endfunction",
        "task": "endtask", "case": "endcase", "generate": "endgenerate", "fork": "join",
        "class": "endclass", "package": "endpackage", "covergroup": "endgroup", "checker": "endchecker",
        "interface": "endinterface", "clocking": "endclocking", "module": "endmodule"}
CLOSE = {v: k for k, v in OPEN.items()} | {"join_any": "fork", "join_none": "fork"}
WORDTOK = re.compile(r"\s*(`?\w+|\S)", re.S)
KEEP_DECL = re.compile(r"^\s*(?:logic|bit|int|integer|localparam|parameter|wire|reg|genvar)\b")


def strip_comments(s):
    """Comments and string contents blanked, same length (so spans map back)."""
    return re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"', lambda m: re.sub(r"[^\n]", " ", m.group(0)), s, flags=re.S)


def items(text):
    """Split text into top-level statements: (start, end) spans. Preprocessor lines are their own items."""
    code = strip_comments(text)
    out, i, n = [], 0, len(code)
    while i < n:
        while i < n and code[i].isspace():
            i += 1
        if i >= n:
            break
        s = i
        if code[i] == "`" and re.match(r"`(ifdef|ifndef|elsif|else|endif|define|undef|include)\b", code[i:]):
            e = code.find("\n", i)
            e = n if e < 0 else e
            out.append((s, e))
            i = e
            continue
        par, blk, prev, tok_last = 0, [], "", ""
        while i < n:
            m = WORDTOK.match(code, i)
            if not m:
                i = n
                break
            prev, tok = tok_last, m.group(1)
            tok_last = tok
            i = m.end()
            if tok in "([{":
                par += 1
            elif tok in ")]}":
                par -= 1
            elif par == 0 and tok in OPEN and not (tok in ("property", "sequence") and prev in ("assert", "assume", "cover", "expect", "restrict")):
                blk.append(tok)
            elif par == 0 and tok in CLOSE and blk:
                blk.pop()
                if not blk:  # block closed: take ": label" and a following "else"
                    m2 = re.match(r"\s*:\s*\w+", code[i:])
                    if m2:
                        i += m2.end()
                    m3 = re.match(r"\s*else\b", code[i:])
                    if m3:
                        i += m3.end()
                        continue
                    break
            elif par == 0 and not blk and tok == ";":
                m3 = re.match(r"\s*else\b", code[i:])  # assert ... ; else  (rare) / if ... ; else
                if m3:
                    i += m3.end()
                    continue
                break
        out.append((s, i))
    return out


def is_concurrent_assert(code):
    return re.match(r"^\s*(?:\w+\s*:\s*)?(?:assert|assume|cover)\s+property\b", code) is not None


def filter_items(text):
    """Keep what concurrent assertions need from a translate_off region."""
    code = strip_comments(text)
    keep = []
    for s, e in items(text):
        c = code[s:e].strip()
        if not c:
            continue
        if re.match(r"`(ifdef|ifndef|elsif|else|endif)\b", c) or is_concurrent_assert(c) or KEEP_DECL.match(c) \
                or re.match(r"^(property|sequence|function)\b", c):  # helpers the assertions call
            keep.append(text[s:e])
        elif GEN.match(c):
            g = filter_generate(text[s:e])
            if g:
                keep.append(g)
    return "\n".join(keep)


GEN = re.compile(r"(for\s*\(\s*genvar\b[^;]*;[^;]*;[^)]*\)|if\s*\((?:[^()]|\([^()]*\))*\)|else)\s*begin\b(\s*:\s*\w+)?", re.S)


def block_end(code, i):
    """Index just past the `end` matching a begin whose body starts at i."""
    depth = 1
    while i < len(code):
        w = WORDTOK.match(code, i)
        if not w:
            break
        i = w.end()
        if w.group(1) == "begin":
            depth += 1
        elif w.group(1) == "end":
            depth -= 1
            if not depth:
                return i
    return len(code)


def filter_generate(t):
    """A generate for, or if/else-if/else chain: each body filtered; empty if nothing is kept."""
    code = strip_comments(t)
    out, i, any_kept = [], 0, False
    while True:
        m = GEN.match(code, i) or GEN.match(code, i + len(code[i:]) - len(code[i:].lstrip()))
        if not m:
            break
        e = block_end(code, m.end())
        inner = filter_items(t[m.end():e - 3])
        any_kept |= bool(inner.strip())
        lab = re.match(r"\s*:\s*\w+", code[e:])
        tail = t[e:e + lab.end()] if lab else ""
        e += lab.end() if lab else 0
        out.append(f"{t[m.start():m.end()]}\n{inner}\nend{tail}")
        els = re.match(r"\s*else\s+", code[e:])
        if not els:
            break
        i = e + len(code[e:]) - len(code[e:].lstrip())
        if code.startswith("else if", i) or re.match(r"else\s+if\b", code[i:]):
            i = i + re.match(r"else\s+", code[i:]).end()
            out.append("else")
    return " ".join(out) if any_kept else ""


def keep_sva(text):
    return REGION.sub(lambda m: "// translate_off region: assertions kept\n" + filter_items(m.group(0)), text)


ASSERT = re.compile(r"((?:\w+\s*:\s*)?(?:assert|assume)\s+property\s*)\(")
SEQ = re.compile(r"##|\[\*|\[->|\[=")
EMBEDDED_ASSUME = re.compile(r"((?:\w+\s*:\s*)?)assume\s+property\b")
# 2-valued model: nothing is ever X (the X-checks become constants, as in the Ibex pairs)
ISUNKNOWN = re.compile(r"\$isunknown\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)")


def split_top(prop, op):
    depth = 0
    for j in range(len(prop) - len(op) + 1):
        depth += prop[j] in "([{"
        depth -= prop[j] in ")]}"
        if depth == 0 and prop.startswith(op, j):
            return prop[:j].strip(), prop[j + len(op):].strip()
    return None


def unparen(x):
    x = x.strip()
    while x.startswith("(") and x.endswith(")"):
        d = 0
        for j, ch in enumerate(x):
            d += ch == "("
            d -= ch == ")"
            if d == 0 and j < len(x) - 1:
                return x
        x = x[1:-1].strip()
    return x


def merge_imp(ante, cons):
    """A |-> (B |-> C)  is  (A && B) |-> C, repeatedly."""
    while True:
        inner = split_top(unparen(cons), "|->")
        if not inner or re.match(r"##", inner[1]):
            return ante, cons
        ante, cons = f"({ante}) && ({inner[0]})", inner[1]


PROC = re.compile(r"\b(always_comb|always_ff|always_latch|always|initial|final)\b")


def proc_start(blank, i):
    """Start of the procedural block that contains index i, or None."""
    for m in reversed(list(PROC.finditer(blank, 0, i))):
        b = re.compile(r"\s*(@\s*(\((?:[^()]|\([^()]*\))*\)|\*))?\s*begin\b").match(blank, m.end())
        if not b:
            return None  # a one-statement block ends before any later assertion
        return m.start() if i < block_end(blank, b.end()) else None
    return None


def lower(text):
    """Returns (text, lowered, dropped)."""
    edits, pos, n, low, drop = [], 0, 0, 0, 0  # (start, end, new) on text
    blank = strip_comments(text)
    for m in ASSERT.finditer(text):
        if blank[m.start()] == " ":
            continue  # inside a comment or string
        if m.start() < pos:
            continue
        i, d = m.end(), 1
        while d and i < len(text):
            d += {"(": 1, ")": -1}.get(text[i], 0)
            i += 1
        body = text[m.end():i - 1]
        code = " ".join(strip_comments(body).split())
        ev = re.match(r"(@\s*\((?:[^()]|\([^()]*\))*\))\s*(disable\s+iff\s*\((?:[^()]|\([^()]*\))*\))?\s*(.*)$", code)
        prop = ev.group(3) if ev else code
        imp1 = split_top(prop, "|->")
        if imp1 and re.match(r"##\s*1\b", imp1[1]):
            nxt = (imp1[0], re.sub(r"^##\s*1\s*", "", imp1[1]))
        else:
            nxt = split_top(prop, "|=>")
        while nxt:  # A |-> B |=> C  is  (A && B) |=> C
            inner = split_top(nxt[0], "|->")
            if not inner:
                break
            nxt = (f"({inner[0]}) && ({inner[1]})", nxt[1])
        if nxt and not SEQ.search(nxt[0] + nxt[1]) and ev and ev.group(1):
            clk = ev.group(1)
            rst = re.match(r"disable\s+iff\s*\((.*)\)$", ev.group(2) or "")
            q = f"__hwe_nx{n}_q"
            n += 1
            reset = f"({rst.group(1)}) ? 1'b0 : " if rst else ""
            pre = f"logic {q}; always_ff {clk} {q} <= {reset}({nxt[0]}); "
            # the flop goes before the assert (and its label), or before the always block around it
            ps = proc_start(blank, m.start())
            a2, c2 = merge_imp(q, nxt[1])  # A |=> B |-> C: B and C are both next cycle
            edits += [(m.start() if ps is None else ps, m.start() if ps is None else ps, pre),
                      (m.start(), i, m.group(1) + f"({clk} {ev.group(2) or ''} {a2} |-> ({c2}))")]
            pos, low = i, low + 1
        elif imp1 and not SEQ.search(prop) and split_top(unparen(imp1[1]), "|->"):
            a2, c2 = merge_imp(*imp1)  # chained same-cycle implications
            edits.append((m.start(), i, m.group(1) + f"({ev.group(1) if ev else ''} {(ev.group(2) or '') if ev else ''} ({a2}) |-> ({c2}))"))
            pos, low = i, low + 1
        elif SEQ.search(prop):
            els = re.match(r"\s*else\s+begin\b", blank[i:])
            semi = block_end(blank, i + els.end()) - 1 if els else blank.find(";", i)  # past any else action
            edits.append((m.start(), semi + 1, "/* dropped by hwe (sequence) */ "))
            pos, drop = semi + 1, drop + 1
    out, at = [], 0
    for s0, e0, new in sorted(edits, key=lambda x: (x[0], x[1])):
        out += [text[at:s0], new]
        at = e0
    res = "".join(out) + text[at:]
    res = EMBEDDED_ASSUME.sub(r"\1assert property", res)  # an internal assume is checked, not trusted
    return ISUNKNOWN.sub("1'b0", res), low, drop
