"""Real headless Chromium -> HTTP -> conversion worker, using disposable fixtures only."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from wsgiref.simple_server import make_server
from zipfile import ZipFile
import json
import os

import pymupdf
from playwright.sync_api import sync_playwright, expect

from factory_http import FactoryServer, factory_application
from factory_jobs import FactoryJobs
from registry_api import LocalRequestHandler, application

MD = "# فرمول\n\n$$x^2$$\n\n| عدد | واحد |\n| --- | --- |\n| ۱۲ | kg |\n\n<script>window.fixtureInjected=true</script>\n"


def main():
    out = Path(os.environ.get("FACTORY_BROWSER_RECEIPTS", "factory-browser-receipts"))
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as temp:
        base = Path(temp)
        archive = base / "sources.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("nested/formula.md", MD)
        bad = base / "broken.zip"
        bad.write_bytes(b"not a zip")
        pdf = base / "mixed.pdf"
        with pymupdf.open() as document:
            document.new_page().insert_text((72, 72), "Fixture measurement: 42 kg")
            document.new_page()
            document.save(pdf)
        loads = []

        def forbidden_loader():
            loads.append(True)
            raise AssertionError("unexpected embedding load")

        db = base / "registry.sqlite3"
        service = FactoryJobs(base / "factory", db, e5=base / "not-installed", loader=forbidden_loader)
        app = factory_application(service, application(db), None)
        with make_server("127.0.0.1", 0, app, server_class=FactoryServer,
                         handler_class=LocalRequestHandler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}"
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    page = browser.new_page(viewport={"width": 1280, "height": 900}, accept_downloads=True)
                    page.set_default_timeout(20000)
                    errors = []
                    page.on("pageerror", lambda exc: errors.append(str(exc)))
                    page.goto(url + "/factory/corpora")
                    page.locator("#corpus-id").fill("fixture")
                    page.locator("#corpus-label").fill("پیکره آزمایشی")
                    page.get_by_role("button", name="ایجاد پیکره").click()
                    page.wait_for_url("**/factory/upload?corpus=fixture")
                    expect(page.locator("html")).to_have_attribute("dir", "rtl")
                    page.locator("#sources").set_input_files([archive, pdf, bad])
                    page.get_by_role("button", name="شروع تبدیل", exact=True).click()
                    expect(page.get_by_text("آمادهٔ بازبینی", exact=True)).to_be_visible(timeout=60000)
                    rejected = page.get_by_role("table").filter(has=page.get_by_role("columnheader", name="فایل ردشده", exact=True))
                    rejected_row = rejected.get_by_role("row").filter(has=page.get_by_role("cell", name="broken.zip", exact=True))
                    expect(rejected_row).to_have_count(1)
                    expect(rejected_row.get_by_role("cell", name="ZIP خراب، ناایمن یا خارج از محدودیت است.", exact=True)).to_be_visible()
                    page.screenshot(path=out / "conversion.png", full_page=True)
                    job_url = page.url
                    page.reload()
                    expect(page.get_by_text("آمادهٔ بازبینی", exact=True)).to_be_visible()
                    assert page.url == job_url
                    state = page.request.get(url + "/factory/api/state").json()
                    assert not state["model_loaded"] and not state["gemini"] and not loads
                    assert len(state["jobs"]) == 1 and len(state["documents"]) == 2, state
                    assert not db.exists(), "conversion must not create an index registry"
                    docs = {d["source"]["name"]: d for d in state["documents"]}
                    md = docs["nested/formula.md"]
                    mixed = docs["mixed.pdf"]
                    assert md["source"]["archive_sha256"] == sha256(archive.read_bytes()).hexdigest()
                    detail = page.request.get(url + "/factory/api/docs/" + mixed["id"]).json()
                    assert detail["sidecar"]["pages_without_text"] == [2], detail
                    assert "ocr_review_required" in detail["sidecar"]["warnings"]
                    assert "42 kg" in detail["markdown"]
                    assert all(b.get("page") != 2 for b in detail["sidecar"]["blocks"])
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="دانلود ZIP مشتقات").click()
                    with ZipFile(downloaded.value.path()) as z:
                        manifest = json.loads(z.read("manifest.json"))
                        assert len(manifest["documents"]) == 2
                        assert set(z.namelist()) == {"manifest.json", *(d["id"] + ext for d in state["documents"] for ext in (".md", ".json"))}
                        assert z.read(md["id"] + ".md") == MD.encode()
                    page.get_by_role("link", name="بازبینی سندها").click()
                    row = page.get_by_role("row").filter(has_text="nested/formula.md")
                    row.get_by_role("link", name="بازبینی").click()
                    expect(page.get_by_role("heading", name="پیش‌نمایش Markdown")).to_be_visible()
                    expect(page.get_by_label("کد LaTeX")).to_contain_text("x^2")
                    expect(page.get_by_role("cell", name="۱۲", exact=True)).to_be_visible()
                    assert page.evaluate("window.fixtureInjected === undefined")
                    page.screenshot(path=out / "review.png", full_page=True)
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="دانلود Markdown").click()
                    assert downloaded.value.path().read_bytes() == MD.encode()
                    page.locator("#reviewer").fill("CI fixture reviewer")
                    page.locator("#review-note").fill("Synthetic fixture, not product acceptance")
                    page.get_by_role("button", name="تأیید تبدیل").click()
                    expect(page.get_by_text("تأییدشده", exact=True)).to_be_visible()
                    assert page.request.post(url + "/factory/api/jobs", data={"corpus": "fixture"}).status == 403
                    page.set_viewport_size({"width": 375, "height": 812})
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "mobile page overflow"
                    page.screenshot(path=out / "review-mobile.png", full_page=True)
                    page.goto(url + "/factory/corpora")
                    expect(page.locator("nav")).to_be_visible()
                    page.keyboard.press("Tab")
                    expect(page.locator(".skip")).to_be_focused()
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "mobile corpora overflow"
                    assert not errors, errors
                    assert not loads and service.embedder is None and not db.exists()
                    browser.close()
                    print("PASS: real Chromium conversion, refresh, ZIP and Markdown download, provenance, PDF quarantine, review, CSRF, no model/index")
            finally:
                service.close()
                server.shutdown()
                thread.join(timeout=10)
                assert not thread.is_alive()


if __name__ == "__main__":
    main()
