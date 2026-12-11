#!/usr/bin/env python3
"""Word redlines with real tracked changes and comments. Standard library only.

  redline.py paras  in.docx                       numbered paragraphs (accepted view)
  redline.py apply  in.docx edits.json out.docx   write tracked changes and comments
  redline.py text   in.docx accept|reject         plain text of one view
  redline.py clean  in.docx out.docx              accept every change, drop comments
  redline.py check  original.docx redline.docx    reject-all must equal the original

edits.json: list of edits, applied in order. "p" is the paragraph number from `paras` on the ORIGINAL.
  {"p":12,"old":"exact words","new":"replacement","comment":"why"}   new "" deletes
  {"p":12,"after":"exact words","new":" added words","comment":"why"}
  {"p":12,"insert_para_after":["New paragraph"],"comment":"why"}
  {"p":12,"delete_para":true,"comment":"why"}
  {"p":12,"on":"exact words","comment":"a question, no change"}
Never edits in place.
"""
import sys, json, zipfile, copy, datetime
from xml.dom import minidom
AUTHOR, INITIALS = "Our Company", "OC"   # change these two to your name
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DATE = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:00Z")

def load(path):
    z = zipfile.ZipFile(path)
    return [(i, z.read(i.filename)) for i in z.infolist()]
def part(files, name):
    return next((d for i, d in files if i.filename == name), None)
def els(node, tag):
    return list(node.getElementsByTagName(tag))
def parent_in(n, tags, stop=None):
    n = n.parentNode
    while n is not None and n is not stop:
        if n.nodeName in tags: return n
        n = n.parentNode
def paras(doc):
    # skip text-box fallbacks so a paragraph is never counted twice
    return [p for p in els(doc, "w:p") if not parent_in(p, ("mc:Fallback",))]
def own(p, n):
    return parent_in(n, ("w:p",)) is p
def runs(p):
    return [r for r in els(p, "w:r") if own(p, r)]
def rtext(r):
    o = ""
    for c in r.childNodes:
        if c.nodeName in ("w:t", "w:delText"): o += "".join(x.data for x in c.childNodes if x.nodeType in (3, 4))
        elif c.nodeName == "w:tab": o += "\t"
        elif c.nodeName in ("w:br", "w:cr"): o += "\n"
        elif c.nodeName == "w:noBreakHyphen": o += "-"
    return o
def ptext(p, view):
    o = ""
    for r in runs(p):
        d, i = parent_in(r, ("w:del", "w:moveFrom"), p), parent_in(r, ("w:ins", "w:moveTo"), p)
        if view == "accept" and d: continue
        if view == "reject" and i: continue
        o += rtext(r)
    return o
def mark(p, tag):
    for pr in p.childNodes:
        if pr.nodeName == "w:pPr":
            for rp in pr.childNodes:
                if rp.nodeName == "w:rPr":
                    for c in rp.childNodes:
                        if c.nodeName == tag: return c
def lines(doc, view):
    out, carry = [], ""
    for p in paras(doc):
        t = carry + ptext(p, view); carry = ""
        if view == "accept" and mark(p, "w:del"): carry = t; continue
        if view == "reject" and mark(p, "w:ins"): carry = t; continue
        out.append(t)
    if carry: out.append(carry)
    return out

class Redliner:
    def __init__(s, files):
        s.files = files
        s.doc = minidom.parseString(part(files, "word/document.xml"))
        used = [int(n.getAttribute("w:id")) for t in ("w:ins", "w:del") for n in els(s.doc, t) if n.getAttribute("w:id").lstrip("-").isdigit()]
        s.n = max(used + [9000]); s.comments = []
        c = part(files, "word/comments.xml")
        s.cdoc = minidom.parseString(c) if c else minidom.parseString(f'<w:comments xmlns:w="{W}"/>')
        s.newc = c is None
        s.cid = max([int(x.getAttribute("w:id")) for x in els(s.cdoc, "w:comment")] + [-1])
        s.P = paras(s.doc)
        for p in s.P: s.normalize(p)
    def E(s, tag, **a):
        e = s.doc.createElement(tag)
        for k, v in a.items(): e.setAttribute("w:" + k, v)
        return e
    def track(s, tag):
        s.n += 1
        return s.E(tag, id=str(s.n), author=AUTHOR, date=DATE)
    def rpr(s, r):
        for c in r.childNodes:
            if c.nodeName == "w:rPr": return c.cloneNode(True)
    def normalize(s, p):
        """one content child per run, so any words can be split out cleanly"""
        for r in runs(p):
            kids = [c for c in r.childNodes if c.nodeType == 1 and c.nodeName != "w:rPr"]
            if len(kids) < 2 or any(c.nodeName in ("w:fldChar", "w:instrText") for c in kids): continue
            for k in kids:
                n = r.cloneNode(False); rp = s.rpr(r)
                if rp: n.appendChild(rp)
                n.appendChild(k); r.parentNode.insertBefore(n, r)
            r.parentNode.removeChild(r)
    def live(s, p):
        return [r for r in runs(p) if not parent_in(r, ("w:del",), p)]
    def mkrun(s, text, rp, tag="w:t"):
        r = s.E("w:r")
        if rp: r.appendChild(rp)
        for i, seg in enumerate(text.split("\t")):
            if i: r.appendChild(s.E("w:tab"))
            if seg:
                t = s.E(tag); t.setAttribute("xml:space", "preserve"); t.appendChild(s.doc.createTextNode(seg)); r.appendChild(t)
        return r
    def cut(s, p, pos):
        """make position pos fall on a run boundary"""
        at = 0
        for r in s.live(p):
            t = rtext(r)
            if at < pos < at + len(t):
                a, b = s.mkrun(t[:pos-at], s.rpr(r)), s.mkrun(t[pos-at:], s.rpr(r))
                r.parentNode.insertBefore(a, r); r.parentNode.insertBefore(b, r); r.parentNode.removeChild(r); return
            at += len(t)
    def span(s, p, words):
        full = "".join(rtext(r) for r in s.live(p))
        if full.count(words) != 1: raise SystemExit(f'"{words[:60]}" found {full.count(words)} times in: {full[:100]}')
        a = full.index(words); b = a + len(words)
        s.cut(p, a); s.cut(p, b); at, out = 0, []
        for r in s.live(p):
            t = rtext(r)
            if t and a <= at and at + len(t) <= b: out.append(r)
            at += len(t)
        return out
    def unhl(s, rp):
        # new words do not inherit the partner's highlighter
        if rp:
            for c in list(rp.childNodes):
                if c.nodeName == "w:highlight": rp.removeChild(c)
        return rp
    def top(s, n):
        while n.parentNode.nodeName in ("w:ins", "w:hyperlink"): n = n.parentNode
        return n
    def delete(s, rs):
        wraps = []
        for r in rs:
            for t in [c for c in r.childNodes if c.nodeName == "w:t"]:
                d = s.E("w:delText"); d.setAttribute("xml:space", "preserve")
                for x in list(t.childNodes): d.appendChild(x)
                r.replaceChild(d, t)
            if wraps and wraps[-1].nextSibling is r: w = wraps[-1]
            else:
                w = s.track("w:del"); r.parentNode.insertBefore(w, r); wraps.append(w)
            w.appendChild(r)
        return wraps
    def inserted(s, text, rp):
        i = s.track("w:ins"); i.appendChild(s.mkrun(text, s.unhl(rp))); return i
    def comment(s, text, first, last):
        s.cid += 1; i = str(s.cid)
        first.parentNode.insertBefore(s.E("w:commentRangeStart", id=i), first)
        e = s.E("w:commentRangeEnd", id=i); last.parentNode.insertBefore(e, last.nextSibling)
        r = s.E("w:r"); r.appendChild(s.E("w:commentReference", id=i)); e.parentNode.insertBefore(r, e.nextSibling)
        d = s.cdoc; c = d.createElement("w:comment")
        for k, v in dict(id=i, author=AUTHOR, date=DATE, initials=INITIALS).items(): c.setAttribute("w:" + k, v)
        for para in text.split("\n"):
            p, r, t = (d.createElement(x) for x in ("w:p", "w:r", "w:t"))
            t.setAttribute("xml:space", "preserve"); t.appendChild(d.createTextNode(para)); r.appendChild(t); p.appendChild(r); c.appendChild(p)
        d.documentElement.appendChild(c); s.comments.append(i)
    def pmark(s, p, tag):
        pr = next((c for c in p.childNodes if c.nodeName == "w:pPr"), None)
        if pr is None: pr = s.E("w:pPr"); p.insertBefore(pr, p.firstChild)
        rp = next((c for c in pr.childNodes if c.nodeName == "w:rPr"), None)
        if rp is None:
            rp = s.E("w:rPr")
            before = next((c for c in pr.childNodes if c.nodeName in ("w:sectPr", "w:pPrChange")), None)
            pr.insertBefore(rp, before)
        rp.insertBefore(s.track(tag), rp.firstChild)
    def edit(s, e):
        p = s.P[e["p"]]; c = e.get("comment")
        if "insert_para_after" in e:
            ref, rp = p, (s.rpr(s.live(p)[0]) if s.live(p) else None); firsts = []
            for text in e["insert_para_after"]:
                n = s.E("w:p"); pr = next((x for x in p.childNodes if x.nodeName == "w:pPr"), None)
                if pr:
                    pr = pr.cloneNode(True)
                    for x in list(pr.childNodes):
                        if x.nodeName in ("w:sectPr", "w:pPrChange"): pr.removeChild(x)
                        if x.nodeName == "w:rPr":
                            s.unhl(x)
                            for y in list(x.childNodes):
                                if y.nodeName in ("w:ins", "w:del"): x.removeChild(y)
                    n.appendChild(pr)
                s.pmark(n, "w:ins"); i = s.inserted(text, rp.cloneNode(True) if rp else None); n.appendChild(i)
                ref.parentNode.insertBefore(n, ref.nextSibling); ref = n; firsts.append(i)
            if c: s.comment(c, firsts[0], firsts[0])
        elif e.get("delete_para"):
            ws = s.delete([r for r in s.live(p) if rtext(r)]); s.pmark(p, "w:del")
            if c: s.comment(c, ws[0], ws[-1])
        elif "after" in e:
            rs = s.span(p, e["after"]); i = s.inserted(e["new"], s.rpr(rs[-1])); last = s.top(rs[-1])
            last.parentNode.insertBefore(i, last.nextSibling)
            if c: s.comment(c, i, i)
        elif "on" in e:
            rs = s.span(p, e["on"]); s.comment(c, s.top(rs[0]), s.top(rs[-1]))
        else:
            rs = s.span(p, e["old"]); rp = s.rpr(rs[0]); ws = s.delete(rs); end = ws[-1]
            if e["new"]:
                i = s.inserted(e["new"], rp); t = s.top(end); t.parentNode.insertBefore(i, t.nextSibling); end = i
            if c: s.comment(c, s.top(ws[0]), end)
    def save(s, out):
        new = {"word/document.xml": s.doc.toxml("UTF-8")}
        if s.comments:
            new["word/comments.xml"] = s.cdoc.toxml("UTF-8")
            if s.newc:
                ct = part(s.files, "[Content_Types].xml").decode()
                new["[Content_Types].xml"] = ct.replace("</Types>", '<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/></Types>').encode()
                rl = part(s.files, "word/_rels/document.xml.rels").decode()
                new["word/_rels/document.xml.rels"] = rl.replace("</Relationships>", '<Relationship Id="rIdourc" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/></Relationships>').encode()
        write(s.files, new, out)

def write(files, new, out):
    import os
    if os.path.exists(out): raise SystemExit("already exists, pick a new name: " + out)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for i, d in files: z.writestr(i.filename, new.pop(i.filename, d))
        for k, v in new.items(): z.writestr(k, v)

def clean(files, out):
    doc = minidom.parseString(part(files, "word/document.xml"))
    for p in paras(doc):
        if mark(p, "w:del"):
            nx = p.nextSibling
            while nx is not None and nx.nodeName != "w:p": nx = nx.nextSibling
            if nx is not None:
                at = next((c for c in nx.childNodes if c.nodeName != "w:pPr"), None)
                for c in [c for c in p.childNodes if c.nodeName != "w:pPr"]: nx.insertBefore(c, at)
                p.parentNode.removeChild(p)
    for t in ("w:del", "w:commentRangeStart", "w:commentRangeEnd", "w:rPrChange", "w:pPrChange"):
        for n in els(doc, t): n.parentNode.removeChild(n)
    for n in els(doc, "w:commentReference"): n.parentNode.parentNode.removeChild(n.parentNode)
    for n in els(doc, "w:ins"):
        while n.firstChild: n.parentNode.insertBefore(n.firstChild, n)
        n.parentNode.removeChild(n)
    import re
    keep = [(i, d) for i, d in files if not re.match(r"word/(comments|people)|word/_rels/comments", i.filename)]
    sub = lambda n, rx: re.sub(rx, "", part(files, n).decode()).encode()
    write(keep, {"word/document.xml": doc.toxml("UTF-8"),
        "[Content_Types].xml": sub("[Content_Types].xml", r'<Override [^>]*/word/(?:comments|people)[^>]*/>'),
        "word/_rels/document.xml.rels": sub("word/_rels/document.xml.rels", r'<Relationship [^>]*Target="/?(?:word/)?(?:comments|people)[^>]*/>')}, out)

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: raise SystemExit(__doc__)
    f = load(a[1]); D = lambda x: minidom.parseString(part(x, "word/document.xml"))
    if a[0] == "paras":
        for n, p in enumerate(paras(D(f))): print(n, "|", ptext(p, "accept"))
    elif a[0] == "text": print("\n".join(lines(D(f), a[2])))
    elif a[0] == "apply":
        r = Redliner(f)
        for e in json.load(open(a[2])): r.edit(e)
        r.save(a[3]); print("wrote", a[3], len(r.comments), "comments")
    elif a[0] == "clean": clean(f, a[2])
    elif a[0] == "check":
        o, n = lines(D(f), "accept"), lines(D(load(a[2])), "reject")
        if o == n: print("PASS: rejecting every change gives the original,", len(o), "paragraphs")
        else:
            import difflib; print("FAIL"); print("\n".join(difflib.unified_diff(o, n, lineterm=""))); sys.exit(1)
