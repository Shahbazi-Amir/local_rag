"""Same-origin import preview and JSON job API for the local registry."""

from secrets import compare_digest, token_urlsafe
from urllib.parse import parse_qs
import json

from ingest_jobs import MAX_UPLOAD_BYTES, MAX_UPLOAD_FILES


def ingest_handler(jobs):
    token = token_urlsafe(24)

    def app(env):
        method, path = env["REQUEST_METHOD"], env["PATH_INFO"]
        if env.get("HTTP_HOST", "").split(":")[0] not in ("127.0.0.1", "localhost"):
            return "403 Forbidden", "application/json", '{"error":"local_only"}'
        if jobs is None:
            return "503 Service Unavailable", "application/json", '{"error":"ingest_unavailable"}'
        if path == "/import" and method == "GET":
            page = '''<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<title>ورود اسناد</title><style>body{font:1rem system-ui;max-width:48rem;margin:3rem auto}
label{display:block;margin:1rem}pre{white-space:pre-wrap}</style>
<h1>ورود اسناد</h1><form id="upload">
<label>پیکره <input name="corpus" required maxlength="160"></label>
<label>فایل‌ها <input name="files" type="file" multiple required></label>
<button>ایجاد پیش‌نویس</button> <button type="button" id="cancel" disabled>توقف</button></form><pre id="result" role="status"></pre>
<a id="job-receipt" hidden>رسید این دسته</a> · <a href="/versions">نسخه‌های پایلوت</a><script>
const form = document.querySelector('#upload');
const result = document.querySelector('#result');
const stop = document.querySelector('#cancel');
const receipt = document.querySelector('#job-receipt');
let jobId;
stop.onclick = async () => {
  const response = await fetch('/api/v1/ingest/cancel', {method:'POST',
    body:JSON.stringify({id:jobId, token:TOKEN})});
  if (!response.ok) result.textContent = 'توقف در این مرحله ممکن نیست.';
};
const labels = {queued:'در صف', indexing:'در حال ایندکس', staging:'در حال ثبت',
                cancelling:'در انتظار توقف', cancelled:'لغو شد', staged:'پیش‌نویس ثبت شد', failed:'ناموفق', interrupted:'متوقف‌شده'};
function read(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve({name:file.name, base64:reader.result.split(',')[1]});
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}
form.onsubmit = async ev => {
  ev.preventDefault();
  form.querySelector('button').disabled = true;
  result.textContent = '';
  receipt.hidden = true;
  try {
    const files = Array.from(form.elements.files.files);
    if (files.length > MAX_FILES || files.reduce((total, file) => total + file.size, 0) > MAX_BYTES)
      throw new Error('حد مجاز فایل‌ها رعایت نشده است.');
    const response = await fetch('/api/v1/ingest', {method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({corpus:form.elements.corpus.value, files:await Promise.all(files.map(read)),
                          token:TOKEN})});
    if (!response.ok) throw new Error('ثبت دسته ممکن نشد.');
    let job = await response.json();
    jobId = job.id;
    receipt.href = "/api/v1/ingest?id=" + encodeURIComponent(jobId);
    receipt.hidden = false;
    stop.disabled = false;
    do {
      result.textContent = labels[job.phase];
      if (['staged', 'failed', 'interrupted', 'cancelled'].includes(job.phase)) break;
      await new Promise(resolve => setTimeout(resolve, 300));
      const poll = await fetch('/api/v1/ingest?id=' + encodeURIComponent(job.id));
      if (!poll.ok) throw new Error('وضعیت دسته قابل خواندن نیست.');
      job = await poll.json();
    } while (true);
    if (job.result?.quarantine?.length)
      result.textContent += '\\nقرنطینه: ' + job.result.quarantine.map(row => row.reason === 'ocr_review_required'
        ? row.source + ' (بازبینی OCR صفحه‌های ' + row.pages.join('، ') + ')' : row.source).join('، ');
    if (job.result?.error === 'resource_limit')
      result.textContent += '\\nکار به دلیل محدودیت منابع متوقف شد.';
  } catch (error) {
    result.textContent = error.message;
  } finally { form.querySelector('button').disabled = false; stop.disabled = true; }
};
</script>'''
            page = (page.replace("TOKEN", json.dumps(token)).replace("MAX_FILES", str(MAX_UPLOAD_FILES))
                    .replace("MAX_BYTES", str(MAX_UPLOAD_BYTES)))
            return "200 OK", "text/html", page
        if not ((path == "/api/v1/ingest" and method in ("GET", "POST")) or
                (path == "/api/v1/ingest/cancel" and method == "POST")):
            return "405 Method Not Allowed", "application/json", '{"error":"method_not_allowed"}'
        try:
            if method == "GET":
                identifier = parse_qs(env.get("QUERY_STRING", "")).get("id", [""])[0]
                status = "200 OK"
            else:
                size = int(env.get("CONTENT_LENGTH") or "0")
                if not 0 < size <= 3_000_000:
                    raise ValueError("invalid payload size")
                payload = json.loads(env["wsgi.input"].read(size))
                key = payload.get("token", "") if isinstance(payload, dict) else ""
                if not isinstance(key, str) or not compare_digest(key.encode(), token.encode()):
                    return "403 Forbidden", "application/json", '{"error":"invalid_token"}'
                if path.endswith("/cancel"):
                    identifier = payload["id"]
                    jobs.cancel(identifier)
                else:
                    identifier = jobs.start(payload["corpus"], payload["files"])
                status = "202 Accepted"
            return status, "application/json", json.dumps(jobs.get(identifier), ensure_ascii=False)
        except LookupError:
            return "404 Not Found", "application/json", '{"error":"unknown_job"}'
        except (ValueError, KeyError, TypeError):
            return "400 Bad Request", "application/json", '{"error":"invalid_batch"}'
        except RuntimeError:
            return "409 Conflict", "application/json", '{"error":"job_busy"}'

    return app
