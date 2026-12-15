"""Review-only decimal glyph disagreement audit on embedded PDF fonts.

Not OCR, not a correction, not a proof of visual glyph identity. Only
unambiguous matching embedded Type0 fonts and decimal glyph mappings are
eligible; unsupported/ambiguous fonts are counted rather than guessed.
"""
from collections import defaultdict
from hashlib import sha256
from math import isfinite
import re
from unicodedata import decimal

DIGITS=tuple(range(0x30,0x3a))+tuple(range(0x660,0x66a))+tuple(range(0x6f0,0x6fa))
MAX_FONTS=128
MAX_FONT_BYTES=8*1024**2
MAX_TRACE_CHARS=200_000


def font_key(name):
    value=re.sub(r"^[A-Z]{6}\+","",name or "")
    return re.sub(r"[^a-z0-9]","",value.casefold())


def digit_map(font):
    possible=defaultdict(set)
    for cp in DIGITS:
        gid=font.has_glyph(cp,fallback=False)
        if gid>0:
            possible[gid].add(decimal(chr(cp)))
    return {gid:next(iter(values)) for gid,values in possible.items() if len(values)==1}


def audit_pdf(path,check=None):
    import pymupdf
    cache={}
    pages=[]
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError("encrypted_pdf")
        for number,page in enumerate(doc,1):
            if check:
                check()
            names=defaultdict(set)
            for xref,ext,kind,base,name,encoding,*_ in page.get_fonts(full=True):
                key=font_key(base)
                if key:
                    names[key].add(xref)
                if xref in cache:
                    for alias in cache[xref].get("aliases",()):
                        names[alias].add(xref)
                    continue
                if len(cache)>=MAX_FONTS:
                    continue
                entry={"aliases":[],"status":"unsupported"}
                cache[xref]=entry
                if kind!="Type0" or encoding!="Identity-H" or ext not in ("ttf","otf","cid","cff"):
                    continue
                try:
                    base_name,_,_,raw=doc.extract_font(xref)
                    if not raw or len(raw)>MAX_FONT_BYTES:
                        continue
                    font=pymupdf.Font(fontbuffer=raw)
                    mapping=digit_map(font)
                    aliases={font_key(base_name),font_key(font.name),key}-{""}
                    entry.update(aliases=sorted(aliases),status="mapped" if mapping else "no_decimal_map",
                                 digits=mapping,font_sha256=sha256(raw).hexdigest())
                    for alias in aliases:
                        names[alias].add(xref)
                except (ValueError,RuntimeError,TypeError):
                    entry["status"]="unreadable_font"
            examined=eligible=unsupported=ambiguous=0
            disagreements=[]
            trace=page.get_texttrace()
            for span in trace:
                if check:
                    check()
                if span.get("type") not in (0,1) or span.get("opacity",1)<=0:
                    continue
                matches=names.get(font_key(span.get("font","")),set())
                entry=cache.get(next(iter(matches)),{}) if len(matches)==1 else {}
                for cp,gid,origin,bbox in span["chars"]:
                    examined+=1
                    if examined>MAX_TRACE_CHARS:
                        raise ValueError("pdf_digit_audit_trace_limit")
                    actual=decimal(chr(cp),None) if 0<=cp<=0x10ffff else None
                    if len(matches)>1:
                        ambiguous+=actual is not None
                        continue
                    if entry.get("status")!="mapped":
                        unsupported+=actual is not None
                        continue
                    expected=entry["digits"].get(gid)
                    if expected is None:
                        unsupported+=actual is not None
                        continue
                    eligible+=1
                    if actual==expected:
                        continue
                    if len(bbox)!=4 or not all(isfinite(v) for v in bbox) or bbox[0]>=bbox[2] or bbox[1]>=bbox[3]:
                        continue
                    disagreements.append({"page":number,"bbox":list(bbox),"font_xref":next(iter(matches)),
                        "font_sha256":entry["font_sha256"],"glyph_id":gid,"extracted_decimal":actual,
                        "embedded_map_decimal":expected})
            pages.append({"page":number,"trace_chars":examined,"eligible_decimal_glyphs":eligible,
                "unsupported_extracted_decimal":unsupported,"ambiguous_extracted_decimal":ambiguous,
                "disagreements":disagreements})
    return {"schema":"pdf-decimal-glyph-audit.v1","pages":pages,"fonts_seen":len(cache),
            "mapped_fonts":sum(e["status"]=="mapped" for e in cache.values()),
            "interpretation":"embedded cmap vs PDF texttrace; manual original-page comparison required; no correction"}
