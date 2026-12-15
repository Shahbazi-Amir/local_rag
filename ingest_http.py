"""Same-origin import preview and JSON job API for the local registry."""

from secrets import compare_digest, token_urlsafe
from urllib.parse import parse_qs
import json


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
<button>ایجاد پیش‌نویس</button></form><pre id="result" role="status"></pre>
<a href="/">رجیستر دانش</a><script>
const form = document.querySelector('#upload');
const result = document.querySelector('#result');
const labels = {queued:'در صف', indexing:'در حال ایندکس', staging:'در حال ثبت',
                staged:'پیش‌نویس ثبت شد', failed:'ناموفق', interrupted:'متوقف‌شده'};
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
  try {
    const files = Array.from(form.elements.files.files);
    if (files.length > 8 || files.reduce((total, file) => total + file.size, 0) > 2000000)
      throw new Error('حد مجاز فایل‌ها رعایت نشده است.');
    const response = await fetch('/api/v1/ingest', {method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({corpus:form.elements.corpus.value, files:await Promise.all(files.map(read)),
                          token:TOKEN})});
    if (!response.ok) throw new Error('ثبت دسته ممکن نشد.');
    let job = await response.json();
    do {
      result.textContent = labels[job.phase];
      if (['staged', 'failed', 'interrupted'].includes(job.phase)) break;
      await new Promise(resolve => setTimeout(resolve, 300));
      const poll = await fetch('/api/v1/ingest?id=' + encodeURIComponent(job.id));
      if (!poll.ok) throw new Error('وضعیت دسته قابل خواندن نیست.');
      job = await poll.json();
    } while (true);
    if (job.result?.quarantine?.length)
      result.textContent += '\\nقرنطینه: ' + job.result.quarantine.map(row => row.source).join('، ');
  } catch (error) {
    result.textContent = error.message;
  } finally { form.querySelector('button').disabled = false; }
};
</script>'''.replace("TOKEN", json.dumps(token))
            return "200 OK", "text/html", page
        if path != "/api/v1/ingest" or method not in ("GET", "POST"):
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
