#!/usr/bin/env python3 -I
"""Parse SARIT Mahabharata (Devanagari TEI) into parsed/sarit_NN.json. Stdlib only."""
import json, re, sys, unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

NS = "{http://www.tei-c.org/ns/1.0}"
XMLID = "{http://www.w3.org/XML/1998/namespace}id"
ROOT = Path(__import__('os').environ.get('MBH_DIR', 'sources/mahabharata')).resolve()
SRC = ROOT / "raw/sarit/mahabharata-devanagari.xml"
OUT = ROOT / "parsed"
unmapped = []


def tag(e):
    return e.tag.replace(NS, "") if isinstance(e.tag, str) else "#comment"


def norm(s):
    return unicodedata.normalize("NFC", re.sub(r"\s+", " ", s)).strip()


def text(e, notes=None):
    """Full text of e (incl. tails of children), skipping <note> (collected to notes)."""
    out = [e.text or ""]
    for c in e:
        if tag(c) == "note":
            if notes is not None:
                notes.append(norm("".join(c.itertext())))
        else:
            out.append(text(c, notes))
        out.append(c.tail or "")
    return "".join(out)


def loc(path, e):
    return "/".join(path) + f"/{tag(e)}" + (f"[@xml:id={e.get(XMLID)}]" if e.get(XMLID) else "")


PAREN = re.compile(r"[(（]([^)）]*)[)）]")
LABEL = re.compile(r"॥\s*([0-9०-९]+)\s*॥")


def unit_from_lg(lg, path):
    xid = lg.get(XMLID)
    notes, lines, segs, kinds = [], [], [], []
    for c in lg:
        t = tag(c)
        if t == "l":
            s = norm(text(c, notes))
            lines.append(s)
            kinds.append(c.get("rend"))
            for sg in c.iter(NS + "seg"):
                segs.append({"n": sg.get("n"), "text": norm(text(sg, notes))})
            for sub in c:
                if tag(sub) not in ("seg", "anchor", "lb", "note"):
                    unmapped.append(f"{loc(path, c)}: unexpected child <{tag(sub)}> (text kept in line)")
        elif t == "note":
            notes.append(norm("".join(c.itertext())))
        else:
            unmapped.append(f"{loc(path, lg)}: child <{tag(c)}> {norm(text(c))[:80]!r}")
    allspeak = bool(lines) and all(k == "speak" for k in kinds)
    m = re.search(r"-(\d+)$", xid or "")
    verse = int(m.group(1)) if m else None
    joined = " ".join(lines)
    labels = LABEL.findall(joined)
    if allspeak:
        kind = "speaker"
    elif lg.get("type") or (verse and verse > 0):
        kind = "verse"
    else:
        kind = "other"
    u = {"xml_id": xid, "kind": kind, "verse": verse if kind == "verse" else None,
         "verse_label_printed": labels[-1] if labels else None,
         "type": lg.get("type"), "lines": lines}
    if any(kinds):
        u["line_rend"] = kinds
    if lg.get("corresp"):
        u["corresp"] = lg.get("corresp")
    if segs:
        u["pada_segments"] = segs
    u["variants_or_parenthesised"] = PAREN.findall(joined)
    u["notes"] = notes
    return u


def walk_children(div, path, ctx, container=None):
    """ctx: dict with units, footnotes, topic, head, extras."""
    for c in div:
        t = tag(c)
        p2 = path
        if t == "head":
            if container is None and ctx["head"] is None:
                ctx["head"] = norm(text(c))
            else:
                ctx["units"].append({"xml_id": c.get(XMLID), "kind": "other", "verse": None,
                                     "verse_label_printed": None, "type": "head", "lines": [norm(text(c))],
                                     "variants_or_parenthesised": [], "notes": [], "container": container})
        elif t == "p":
            notes = []
            s = norm(text(c, notes))
            rend = c.get("rend")
            if rend == "topic" and container is None:
                ctx["topic"] = s
            elif rend == "footnotes":
                ctx["footnotes"].append(s)
            else:
                anchors = [a.get(XMLID) for a in c.iter(NS + "anchor")]
                kind = "speaker" if (rend == "text" and re.search(r"(उवाच|उवाच\s*[।॥]?)\s*$", s)) else "prose"
                if rend == "śrī":
                    kind = "other"
                u = {"xml_id": anchors[0] if anchors else None, "kind": kind, "verse": None,
                     "verse_label_printed": (LABEL.findall(s) or [None])[-1], "type": None,
                     "p_rend": rend, "lines": [s], "variants_or_parenthesised": PAREN.findall(s),
                     "notes": notes}
                if container:
                    u["container"] = container
                ctx["units"].append(u)
        elif t == "lg":
            u = unit_from_lg(c, path)
            if container:
                u["container"] = container
            ctx["units"].append(u)
        elif t == "div":
            cont = c.get("type") or c.get(XMLID) or "div"
            walk_children(c, path + [f"div[{cont}]"], ctx, container=cont)
        elif t == "note":
            ctx["units"].append({"xml_id": c.get(XMLID), "kind": "other", "verse": None,
                                 "verse_label_printed": None, "type": "note", "lines": [norm("".join(c.itertext()))],
                                 "variants_or_parenthesised": [], "notes": [], "container": container})
        elif t in ("pb", "anchor", "lb"):
            unmapped.append(f"{loc(path, c)}: <{t}> milestone {dict(c.attrib)}")
        else:
            unmapped.append(f"{loc(path, c)}: unhandled <{t}> {norm(text(c))[:80]!r}")


KW_MAUSALA = ["मुसल", "द्वारका", "वृष्णि", "प्रभास", "बभ्रु", "दारुक", "साम्ब"]
KW_ASRAMA = ["आश्रम", "धृतराष्ट्र", "गान्धारी", "विदुर", "कुन्ती", "सञ्जय", "वनवास"]


def main():
    tree = ET.parse(SRC)
    root = tree.getroot()
    body = root.find(f".//{NS}body")
    for c in root:
        if tag(c) != "text":
            unmapped.append(f"/TEI/{tag(c)}: teiHeader (metadata, not chant text)")
    for c in root.find(f"{NS}text"):
        if tag(c) != "body":
            unmapped.append(f"/TEI/text/{tag(c)}: front/back matter {norm(text(c))[:100]!r}")
    summary = {"source": str(SRC.name), "parvans": {}, "notes": [
        "XML comments (e.g. '#### new file' markers) are not parsed (ElementTree drops them)."]}
    for pv in body:
        if tag(pv) != "div":
            unmapped.append(f"/TEI/text/body/{tag(pv)}")
            continue
        n = int(pv.get("n"))
        path = [f"parvan[{pv.get('n')}]"]
        title = norm(text(pv.find(f"{NS}head")))
        preface, adhs = [], []
        pctx = {"units": [], "footnotes": [], "topic": None, "head": "x", "extras": []}
        for c in pv:
            t = tag(c)
            if t == "head":
                continue
            if t == "div" and re.search(r"adhy.*?(\d+)$", c.get(XMLID) or ""):
                anum = int(re.search(r"(\d+)$", c.get(XMLID)).group(1))
                ctx = {"units": [], "footnotes": [], "topic": None, "head": None}
                walk_children(c, path + [f"adhyaya[{anum}]"], ctx)
                adhs.append({"adhyaya": anum, "xml_id": c.get(XMLID), "head": ctx["head"],
                             "topic": ctx["topic"], "units": ctx["units"], "footnotes": ctx["footnotes"]})
            elif t == "div":  # closing / stray div at parvan level
                ctx = {"units": [], "footnotes": [], "topic": None, "head": "x"}
                cont = c.get("type") or c.get(XMLID) or "div"
                walk_children(c, path + [f"div[{cont}]"], ctx, container=cont)
                if adhs:
                    adhs[-1]["units"].extend(ctx["units"])
                    adhs[-1]["footnotes"].extend(ctx["footnotes"])
                    unmapped.append(f"{'/'.join(path)}/div[{cont}]: parvan-level div attached to last adhyaya {adhs[-1]['adhyaya']} with container={cont!r}")
                else:
                    preface.extend(ctx["units"])
            elif t == "p":
                preface.append(norm(text(c)))
            else:
                unmapped.append(f"{loc(path, c)}: parvan-level <{t}> {dict(c.attrib)}")
        allt = " ".join(" ".join(u["lines"]) for a in adhs for u in a["units"])
        sm = sum(allt.count(k) for k in KW_MAUSALA)
        sa = sum(allt.count(k) for k in KW_ASRAMA)
        content = {"mausala_score": sm, "asramavasika_score": sa}
        first = next((u["lines"][:2] for a in adhs[:1] for u in a["units"] if u["kind"] == "verse"), None)
        out = {"parvan_n_xml": n, "xml_id": pv.get(XMLID), "title": title, "preface": preface,
               "first_verse_lines_adhyaya1": first, "content_scores": content, "adhyayas": adhs}
        if n in (15, 16):
            out["parvan_by_content"] = ("mausala" if sm > sa else "asramavasika") if sm != sa else None
            out["parvan_by_content_n"] = None if out["parvan_by_content"] is None else \
                (16 if out["parvan_by_content"] == "mausala" else 15)  # canonical order: 15 Asramavasika, 16 Mausala
            # flag: XML n differs from canonical number of the content actually present
            out["swap_flag"] = out["parvan_by_content_n"] is not None and out["parvan_by_content_n"] != n
            out["adhyaya_count_xml"] = len(adhs)
        (OUT / f"sarit_{pv.get('n')}.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        kinds = {}
        for a in adhs:
            for u in a["units"]:
                kinds[u["kind"]] = kinds.get(u["kind"], 0) + 1
        summary["parvans"][pv.get("n")] = {
            "xml_id": pv.get(XMLID), "title": title, "adhyaya_count": len(adhs),
            "unit_counts": kinds, "verse_count": kinds.get("verse", 0),
            "first_verse_lines_adhyaya1": first, "content_scores": content,
            **{k: out[k] for k in ("parvan_by_content", "parvan_by_content_n", "swap_flag") if k in out}}
    exp = {1: 260, 15: 41, 16: 9, 17: 3}
    summary["expected_vs_actual_adhyayas"] = {
        str(k): {"expected": v, "xml": summary["parvans"][f"{k:02d}"]["adhyaya_count"]} for k, v in exp.items()}
    summary["note_15_16"] = ("XML n=15 (id mausalaparva, title Mausala) has 9 adhyayas of Mausala content; XML n=16 (id asramavasikaparva) has 41 adhyayas of Asramavasika content. Canonical/Manipal numbering is 15=Asramavasika(41), 16=Mausala(9), so XML labels n are swapped vs canonical; id, head and content agree with each other. Not fixed; see swap_flag.")
    (OUT / "sarit_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "sarit_unmapped.txt").write_text("\n".join(unmapped) + "\n", encoding="utf-8")
    print(json.dumps(summary["expected_vs_actual_adhyayas"]), len(unmapped), "unmapped")


main()
