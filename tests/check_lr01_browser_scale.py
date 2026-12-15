"""Large diagnostic browser lifecycle over pinned public PQuAD lead passages."""

from hashlib import sha256
import json
from time import monotonic

from generation import Claim, GenerationResult
from ingest_jobs import MAX_UPLOAD_FILES
from knowledge_chat import chat_history
from knowledge_registry import list_drafts
from knowledge_versions import move_active, search_active
from release_review import pinned_release_review

CORPUS = "browser-scale-dev"
FIELD_NAMES = ("id", "corpus_id", "membership_sha256", "model_revision", "dense_sha256", "sparse_sha256")


def fixture_generate(_question, hits, _version):
    if not hits:
        return GenerationResult("fixture", "browser-scale", "no_evidence", (), "extractive")
    chunk = hits[0][0]
    return GenerationResult("fixture", "browser-scale", "answered", (Claim(chunk.quote, (chunk,)),),
                            "extractive")


def inputs(folder):
    provenance = json.loads((folder / "source.json").read_bytes())
    raw = (folder / "validation.json").read_bytes()
    if (provenance["path"] != "Dataset/Validation.json"
            or sha256(raw).hexdigest() != provenance["sha256"]):
        raise ValueError("requires the pinned public validation split")
    articles = sorted(json.loads(raw)["data"], key=lambda row: sha256(row["title"].encode()).hexdigest())
    assert len(articles) == len({row["title"] for row in articles}) == 120
    files = [{"name": f"article-{i:03d}.txt",
              "text": f"lrarticle{i:03d}\n{row['paragraphs'][0]['context']}"}
             for i, row in enumerate(articles)]
    return provenance, files


def run_scale(folder, evaluate, wait_for, db, work, jobs):
    provenance, files = inputs(folder)
    policy = sha256(b"isolated browser scale test only").hexdigest()
    stages = []

    class CountedEncoder:
        calls = 0

        def __init__(self, encoder):
            self.encoder = encoder

        def encode(self, texts, **kwargs):
            self.calls += len(texts)
            return self.encoder.encode(texts, **kwargs)

    counter = CountedEncoder(jobs.embedder)
    jobs.embedder = counter

    def upload(rows):
        if evaluate("location.pathname") != "/import":
            evaluate("location.href='/import'; true")
        wait_for("location.pathname === '/import' && !!document.querySelector('[name=files]')")
        ids = {x["id"] for x in list_drafts(db)} if stages else set()
        started = monotonic()
        before = counter.calls
        evaluate("(() => { const filesToUpload = " + json.dumps(rows) + "; const uploadCorpus = "
                 + json.dumps(CORPUS) + ";" + """
            const batch = new DataTransfer();
            for (const row of filesToUpload) batch.items.add(new File([row.text], row.name));
            document.querySelector('[name=files]').files = batch.files;
            document.querySelector('[name=corpus]').value = uploadCorpus;
            document.querySelector('#upload').requestSubmit();
            return true;
        })()""")
        wait_for("""(() => {
            const status = document.querySelector('#result').textContent;
            return ['پیش‌نویس ثبت شد','ناموفق','لغو شد','متوقف‌شده','ثبت دسته ممکن نشد.']
              .some(text => status.includes(text));
        })()""", timeout=180)
        status = evaluate("document.querySelector('#result').textContent")
        assert status == "پیش‌نویس ثبت شد", status
        [draft] = [row for row in list_drafts(db) if row["id"] not in ids]
        stages.append({"documents": len(rows), "chunks": draft["members"], "version_id": draft["id"],
                       "stage_seconds": monotonic() - started, "new_encoder_inputs": counter.calls - before})
        assert draft["members"] >= len(rows)
        return draft

    def confirm(draft, previous, retired=()):
        evidence = work / f"{draft['id']}.fixture-review.json"
        evidence.write_text(json.dumps({"schema": "release-review.v1", "operation": "confirm",
                                        "policy_sha256": policy, "gates": {"G1": "PASS", "G2": "PASS"},
                                        "target": {key: draft[key] for key in FIELD_NAMES},
                                        "review_reference": "isolated browser scale fixture"}))
        verify = pinned_release_review(evidence, sha256(evidence.read_bytes()).hexdigest(), policy, "confirm")
        move_active(db, draft["id"], previous, verify, retire_source_hashes=retired)

    def chat(artifact_marker, filename):
        evaluate(f"location.href='/chat?corpus={CORPUS}'; true")
        wait_for("location.pathname === '/chat' && !!document.querySelector('textarea[name=q]')")
        assert not evaluate("!!document.querySelector('article')")
        evaluate("document.querySelector('textarea[name=q]').value=" + json.dumps(artifact_marker)
                 + ";document.forms[0].requestSubmit(); true")
        wait_for("!!document.querySelector('article details summary')")
        assert filename in evaluate("document.querySelector('article bdi').textContent")
        evaluate("document.querySelector('article details summary').click(); true")
        assert evaluate("document.querySelector('article details').open")
        assert artifact_marker in evaluate("document.querySelector('article blockquote').textContent")

    a, b = files[:100], files[100:]
    first = upload(a)
    confirm(first, None)
    chat("lrarticle000", "article-000.txt")
    combined = upload(files)
    assert search_active(db, CORPUS, "lrarticle000")[0] == first["id"]
    confirm(combined, first["id"])
    assert search_active(db, CORPUS, "lrarticle000")[1] and search_active(db, CORPUS, "lrarticle100")[1]
    final = upload(b)
    assert stages[0]["new_encoder_inputs"] > stages[1]["new_encoder_inputs"] > stages[2]["new_encoder_inputs"] == 0
    confirm(final, combined["id"], [sha256(row["text"].encode()).hexdigest() for row in a])
    chat("lrarticle100", "article-100.txt")
    assert not search_active(db, CORPUS, "lrarticle000")[1]
    assert [turn["version_id"] for turn in chat_history(db, CORPUS)] == [final["id"]]
    try:
        move_active(db, combined["id"], final["id"], lambda *_: "isolated fixture rollback", rollback=True)
    except ValueError as exc:
        assert "retired source" in str(exc), exc
    else:
        raise AssertionError("retired browser corpus returned")
    try:
        jobs.start(CORPUS, [{}] * (MAX_UPLOAD_FILES + 1))
    except ValueError as exc:
        assert "invalid batch" in str(exc)
    else:
        raise AssertionError("too many files accepted")
    return {"source": provenance, "split": "diagnostic validation lead paragraphs", "stages": stages,
            "file_limit": MAX_UPLOAD_FILES, "too_many_files_rejected": True,
            "two_citations_opened": True, "old_history_hidden": True, "retired_rollback_rejected": True,
            "generation": "fixture", "test_accessed": False}
