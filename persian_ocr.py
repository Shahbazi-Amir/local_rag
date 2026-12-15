"""Isolated Tesseract.js worker for Persian PDF image pages."""

from dataclasses import dataclass
from hashlib import file_digest
from io import BytesIO
import json
from pathlib import Path

from light_runtime import SESSION, run_ocr


@dataclass(frozen=True)
class TesseractPersian:
    runtime: Path
    traineddata_sha256: str
    dpi: int = 300
    segmentation: str = "auto"
    preprocess: str = "none"

    def __post_init__(self):
        if self.segmentation not in ("auto", "single-block"):
            raise ValueError("unsupported OCR segmentation")
        if self.preprocess not in ("none", "autocontrast"):
            raise ValueError("unsupported OCR preprocessing")

    @property
    def revision(self):
        base = f"tessjs6.0.1-fas-best-{self.traineddata_sha256}-{self.dpi}dpi"
        if self.segmentation == "auto" and self.preprocess == "none":
            return base
        return f"{base}:psm={self.segmentation}:prep={self.preprocess}"

    def __call__(self, page, language, order):
        with SESSION.work():
            return self._extract(page, language, order)

    def _extract(self, page, language, order):
        import fitz

        if language != "fas":
            raise ValueError("isolated worker requires fas")
        data = self.runtime / "node_modules/@tesseract.js-data/fas/4.0.0_best_int/fas.traineddata.gz"
        with data.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != self.traineddata_sha256:
                raise ValueError("OCR language SHA-256 mismatch")
        if self.dpi <= 0 or page.rect.get_area() * (self.dpi / 72) ** 2 > 25_000_000:
            raise ValueError("OCR page exceeds pixel budget")
        engine = Path(__file__).with_name("tesseract_page.cjs")
        split = (page.rect.x0 + page.rect.x1) / 2
        clips = (page.rect,)
        if order == "rtl-two-columns":
            clips = (fitz.Rect(split, page.rect.y0, page.rect.x1, page.rect.y1),
                     fitz.Rect(page.rect.x0, page.rect.y0, split, page.rect.y1))
        blocks = []
        for clip in clips:
            rendered = page.get_pixmap(dpi=self.dpi, alpha=False, clip=clip)
            image = rendered.tobytes("png")
            if self.preprocess == "autocontrast":
                from PIL import Image, ImageOps

                with Image.open(BytesIO(image)) as original, BytesIO() as output:
                    ImageOps.autocontrast(original.convert("L"), cutoff=1).save(output, format="PNG")
                    image = output.getvalue()
            output = run_ocr(["node", str(engine), str(self.runtime.resolve()), language,
                              self.segmentation], image, timeout=45)
            scale = 72 / self.dpi
            for row in json.loads(output):
                bounds = row["bounds"]
                rect = fitz.Rect((bounds["x0"] + rendered.x) * scale,
                                 (bounds["y0"] + rendered.y) * scale,
                                 (bounds["x1"] + rendered.x) * scale,
                                 (bounds["y1"] + rendered.y) * scale)
                box = rect * page.derotation_matrix
                blocks.append((*box, row["text"], len(blocks), 0))
        return blocks
