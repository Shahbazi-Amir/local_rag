"""Bounded local raster preview of a verified PDF, no OCR or external renderer."""
from math import isfinite
from pathlib import Path
import sys

MAX_EDGE = 2000
MAX_PIXELS = (MAX_EDGE + 1)**2
MAX_PNG = 12 * 1024**2
PNG = b"\x89PNG\r\n\x1a\n"


def render(path,number):
    import pymupdf
    if type(number) is not int or not 1<=number<=10000:
        raise ValueError("pdf_preview_page_unavailable")
    with pymupdf.open(path,filetype="pdf") as doc:
        if doc.needs_pass or not 1<=number<=len(doc):
            raise ValueError("pdf_preview_page_unavailable")
        page=doc[number-1]
        rect=page.rect
        if not all(isfinite(x) and x>0 for x in (rect.width,rect.height)):
            raise ValueError("pdf_preview_invalid_geometry")
        scale=min(3.2,MAX_EDGE/max(rect.width,rect.height))
        pix=page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),colorspace=pymupdf.csRGB,alpha=False,annots=False)
        if max(pix.width,pix.height)>MAX_EDGE+1 or pix.width*pix.height>MAX_PIXELS:
            raise ValueError("pdf_preview_invalid_geometry")
        raw=pix.tobytes("png")
        if not raw.startswith(PNG) or len(raw)>MAX_PNG:
            raise ValueError("pdf_preview_size_limit")
        return raw


if __name__=="__main__":
    try:
        path,number,output=sys.argv[1:]
        data=render(Path(path),int(number))
        Path(output).write_bytes(data)
    except ValueError:
        raise SystemExit(2)
    except Exception:
        raise SystemExit(3)
