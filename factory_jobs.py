"""Private, resumable Document Factory and explicitly requested knowledge builds."""

from contextlib import closing, nullcontext
from dataclasses import replace
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
from time import monotonic, time
from unicodedata import normalize
from uuid import uuid4
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED

from conversion_archive import ArchiveLimits, BLOCK, SUPPORTED, stage_zip
from document_conversion import SCHEMA, markdown_blocks, render_blocks
from factory_corrections import correct_located_pdf, numeric_audit, require_scan_transcription, scan_transcription, repair_pdf_pages
from factory_validation import (check_embedding_limits, has_unconverted_office_math,
                                source_name, verify_private_file, verify_encoder_pins, table_passage_spans,
                                check_query_limits)
from light_runtime import ResourceStop, checkpoint, close_group
from scientific_conversion import has_unmapped_glyphs, apply_layout_candidates
from factory_storage import (PRIVATE_LIMIT, METADATA_RESERVE, validate_limit, logical_usage,
                             storage_status, require_space)

LIMITS = ArchiveLimits()
ACTIVE_PHASES = {"extracting", "converting", "building", "staging"}
ROOT = Path(__file__).resolve().parent


class Cancelled(RuntimeError):
    pass


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{32,64}", value):
        raise ValueError("invalid_id")
    return value


def corpus_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", value):
        raise ValueError("invalid_corpus")
    return value


class FactoryJobs:
    def __init__(self, root, db, e5=None, *, work=nullcontext, loader=None, reranker=None, reranker_loader=None,
                 private_limit=PRIVATE_LIMIT):
        self.private_limit=validate_limit(private_limit)
        self.root, self.db, self.e5 = root, db, e5
        self.work, self.loader = work, loader or self._load_e5
        self.lock, self.stop = Lock(), Event()
        self.worker = None
        self.current = None
        self.closed = False
        self.embedder = None
        self.reranker, self.reranker_loader = reranker, reranker_loader
        self.score_pairs = None
        for folder in ("jobs", "docs", "corpora", "memberships"):
            (root / folder).mkdir(mode=0o700, parents=True, exist_ok=True)
        for path in (root / "jobs").glob("*/job.json"):
            job = read_json(path)
            if job["phase"] in ACTIVE_PHASES:
                self._mark(job, phase="interrupted", error="restart")
            job_dir = path.parent
            for partial in job_dir.glob("upload-*.tmp"):
                partial.unlink()
            kept = {item["stored"] for item in job.get("uploads", [])}
            for upload in job_dir.glob("source-*"):
                if upload.name not in kept:
                    upload.unlink()
            for partial in job_dir.glob(".work-*"):
                from shutil import rmtree
                rmtree(partial)

    def _load_e5(self):
        model = read_json(ROOT / 'packaging/model-manifest.json')['models']['e5']
        verify_encoder_pins(self.e5, model['revision'], (ROOT / model['files_sha256']).read_text(), self._check)
        from light_runtime import configure_torch
        configure_torch()
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(str(self.e5.resolve()), device="cpu", local_files_only=True,
                                   trust_remote_code=False)

    def _job_path(self, ident):
        return self.root / "jobs" / identifier(ident) / "job.json"

    def _doc_path(self, ident):
        return self.root / "docs" / identifier(ident) / "doc.json"

    def _mark(self, job, **fields):
        job.update(fields)
        job["updated"] = time()
        write_json(self._job_path(job["id"]), job)

    def create_corpus(self, slug, label):
        slug = corpus_id(slug)
        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 120:
            raise ValueError("invalid_label")
        with self.lock:
            self._idle_mutation()
            self.require_space(METADATA_RESERVE)
            path = self.root / "corpora" / (slug + ".json")
            with path.open("x", encoding="utf-8") as stream:
                json.dump({"id": slug, "label": label.strip()}, stream, ensure_ascii=False)

    def corpora(self):
        from knowledge_versions import active_versions
        defined = {row["id"]: row for path in (self.root / "corpora").glob("*.json") if (row := read_json(path))}
        active = active_versions(self.db) if self.db.exists() else []
        for row in active:
            slug = row["corpus_id"]
            entry = defined.setdefault(slug, {"id": slug, "label": slug})
            entry["active"] = row["active_id"]
            membership = self.root / "memberships" / f"{row['active_id']}.json"
            if membership.exists():
                entry["active_documents"] = list(read_json(membership))
        return list(defined.values())

    def _new_job(self, corpus, kind, **fields):
        if corpus not in {row["id"] for row in self.corpora()}:
            raise ValueError("unknown_corpus")
        now = time()
        job = {"id": uuid4().hex, "kind": kind, "corpus": corpus, "created": now, "updated": now, **fields}
        self._job_path(job["id"]).parent.mkdir(mode=0o700)
        self._mark(job)
        return job

    def _idle_mutation(self):
        if self.closed or self.current is not None:
            raise ValueError("factory_busy")

    def new_upload(self, corpus):
        with self.lock:
            self._idle_mutation()
            self.require_space(METADATA_RESERVE)
            return self._new_job(corpus_id(corpus), "conversion", phase="receiving", uploads=[], documents=[], rejected=[])

    def usage(self):
        return logical_usage(self.root,self.db)

    def storage_status(self):
        return storage_status(self.root,self.db,self.private_limit)

    def require_space(self, extra=0):
        return require_space(self.root,self.db,self.private_limit,extra)

    def upload(self, ident, name, size, stream):
        name = normalize("NFC", name)
        if (not name or len(name.encode()) > 240 or name in (".", "..")
                or name.endswith((".", " ")) or any(ord(c) < 32 or c in "\\/:" for c in name)):
            raise ValueError("invalid_filename")
        suffix = Path(name).suffix.lower()
        if suffix not in SUPPORTED | {".zip"}:
            raise ValueError("unsupported_format")
        if not 0 < size <= LIMITS.archive_bytes:
            raise ValueError("upload_size_limit")
        with self.lock:
            self._idle_mutation()
            job = self.get(ident)
            if job["phase"] != "receiving" or self.closed:
                raise ValueError("upload_closed")
            files = job["uploads"]
            if len(files) >= LIMITS.entries or sum(row["bytes"] for row in files) + size > LIMITS.total_bytes:
                raise ValueError("upload_batch_limit")
            if any(row["name"].casefold() == name.casefold() for row in files):
                raise ValueError("duplicate_filename")
            self.require_space(size + METADATA_RESERVE)
            directory = self._job_path(ident).parent
            temp = directory / ("upload-" + uuid4().hex + ".tmp")
            target = directory / ("source-" + uuid4().hex + suffix)
            deadline = monotonic() + LIMITS.seconds
            h, left = sha256(), size
            try:
                with temp.open("xb") as out:
                    while left:
                        if monotonic() > deadline:
                            raise TimeoutError("upload_timeout")
                        block = stream.read(min(BLOCK, left))
                        if not block:
                            raise ValueError("incomplete_upload")
                        out.write(block)
                        h.update(block)
                        left -= len(block)
                self.require_space(METADATA_RESERVE)
                temp.rename(target)
                row = {"name": name, "bytes": size, "sha256": h.hexdigest(), "stored": target.name}
                files.append(row)
                self._mark(job)
                return row
            finally:
                temp.unlink(missing_ok=True)

    def get(self, ident):
        return read_json(self._job_path(ident))

    def recent(self):
        return sorted((read_json(x) for x in (self.root / "jobs").glob("*/job.json")),
                      key=lambda x: x["created"], reverse=True)

    def documents(self, corpus=None):
        return [row for path in sorted((self.root / "docs").glob("*/doc.json"))
                if ((row := read_json(path))["corpus"] == corpus or corpus is None)]

    def _launch(self, job, phase, run):
        if self.closed or self.current is not None:
            raise ValueError("factory_busy")
        self.require_space(METADATA_RESERVE)
        self.stop.clear()
        self.current = job["id"]
        self._mark(job, phase=phase, error=None)
        self.worker = Thread(target=self._run, args=(job, run), daemon=True)
        self.worker.start()
        return job

    def start_conversion(self, ident):
        with self.lock:
            job = self.get(ident)
            if (job["kind"] != "conversion" or job["phase"] not in ("receiving", "cancelled", "failed", "interrupted")
                    or not job["uploads"]):
                raise ValueError("conversion_not_startable")
            return self._launch(job, "extracting", self._convert)

    def retry_index(self, ident):
        with self.lock:
            job = self.get(ident)
            if job["kind"] != "index" or job["phase"] not in ("failed", "cancelled", "interrupted"):
                raise ValueError("index_not_retryable")
            active = next((row.get("active") for row in self.corpora() if row["id"] == job["corpus"]), None)
            if active != job["expected"]:
                raise ValueError("stale_active_version")
            return self._launch(job, "building", self._index)

    def _run(self, job, run):
        # A terminal state is a promise that the resource context has exited.
        # Publish it and release the logical worker slot under the same lock.
        terminal = {"phase": "failed", "error": "processing_failed"}
        try:
            with self.work():
                terminal = run(job)
        except Cancelled:
            terminal = {"phase": "cancelled"}
        except ResourceStop:
            terminal = {"phase": "failed", "error": "resource_limit"}
        except TimeoutError:
            terminal = {"phase": "failed", "error": "processing_timeout"}
        except (ValueError, OSError, RuntimeError) as exc:
            code = str(exc)
            terminal = {"phase": "failed", "error": code if re.fullmatch(r"[a-z_]{1,60}", code) else "processing_failed"}
        except Exception:
            terminal = {"phase": "failed", "error": "processing_failed"}
        finally:
            with self.lock:
                try:
                    self._mark(job, **terminal)
                finally:
                    self.current = None

    def _check(self, group=None):
        if self.stop.is_set():
            raise Cancelled
        checkpoint(group)

    def cancel(self, ident):
        with self.lock:
            job = self.get(ident)
            if self.current != ident or job["phase"] not in ACTIVE_PHASES - {"staging"}:
                raise ValueError("not_cancellable")
            self.stop.set()

    def close(self):
        with self.lock:
            self.closed = True
            self.stop.set()
            worker = self.worker
        if worker:
            worker.join()

    def _convert(self, job):
        directory = self._job_path(job["id"]).parent
        sources, rejected = [], []
        for i, upload in enumerate(job["uploads"]):
            self._check()
            path = directory / upload["stored"]
            if digest(path) != upload["sha256"]:
                raise ValueError("original_sha_mismatch")
            if path.suffix != ".zip":
                if len(sources) >= LIMITS.entries or sum(meta["bytes"] for _, meta in sources) + upload["bytes"] > LIMITS.total_bytes:
                    rejected.append({"name": upload["name"], "reason": "expanded_batch_limit"})
                    continue
                sources.append((path, {"name": upload["name"], "sha256": upload["sha256"], "bytes": upload["bytes"]}))
                continue
            folder = directory / f"archive-{i}"
            try:
                if folder.exists():
                    manifest = read_json(folder / "manifest.json")
                    if manifest["archive_sha256"] != upload["sha256"]:
                        raise ValueError("archive_sha_mismatch")
                else:
                    self.require_space(LIMITS.total_bytes + METADATA_RESERVE)
                    manifest = stage_zip(path, folder, check_cancel=self._check)
                    self.require_space(METADATA_RESERVE)
                members = [row for row in manifest["members"] if row["state"] == "staged"]
                if (len(sources) + len(members) > LIMITS.entries or
                        sum(meta["bytes"] for _, meta in sources) + sum(row["bytes"] for row in members) > LIMITS.total_bytes):
                    raise ValueError("expanded_batch_limit")
                for row in manifest["members"]:
                    source = {"name": row["relative_name"], "bytes": row["bytes"],
                              "archive_name": upload["name"], "archive_sha256": upload["sha256"],
                              "original_member": row["original_member"]}
                    if row["state"] == "staged":
                        sources.append((folder / row["stored_path"], {**source, "sha256": row["sha256"]}))
                    else:
                        rejected.append({**source, "reason": row["reason"]})
            except (BadZipFile, ValueError, TimeoutError) as exc:
                rejected.append({"name": upload["name"], "reason": "invalid_or_over_limit_zip",
                                 "detail": str(exc) if isinstance(exc, (ValueError, TimeoutError)) else "invalid_zip"})
        self._mark(job, phase="converting", files_done=0, files_total=len(sources), blocks_done=0, rejected=rejected)
        completed, total_blocks = [], 0
        for i, (path, source) in enumerate(sources):
            self._check()
            self._mark(job, current_file=source["name"], pages_done=None, pages_total=None)
            ident = sha256(json.dumps([job["id"], source], sort_keys=True).encode()).hexdigest()
            try:
                if self._doc_path(ident).exists():
                    doc = self.get_document(ident)[0]
                else:
                    doc = self._convert_one(job, directory, path, source, ident)
                completed.append(ident)
                total_blocks += doc["blocks"]
            except (TimeoutError, ValueError) as exc:
                rejected.append({**source, "reason": str(exc)})
            self._mark(job, documents=completed, files_done=i + 1, blocks_done=total_blocks, rejected=rejected)
        return {"phase": "converted" if completed else "failed", "current_file": None,
                "error": None if completed else "no_converted_documents"}

    def _convert_one(self, job, directory, path, source, ident):
        reservation=16 * 1024**2
        self.require_space(reservation + METADATA_RESERVE)
        with TemporaryDirectory(prefix=".work-", dir=directory) as work:
            folder = Path(work)
            write_json(folder / "source.json", source)
            process = subprocess.Popen([sys.executable, "-B", str(ROOT / "document_conversion.py"), str(path), work, "--output-file-limit", str(reservation)],
                                       start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = monotonic() + 45
                while process.poll() is None:
                    self._check(process.pid)
                    self.require_space(METADATA_RESERVE)
                    if monotonic() > deadline:
                        raise TimeoutError("document_timeout")
                    if (folder / "progress.json").exists():
                        progress = read_json(folder / "progress.json")
                        if progress.get("pages_done") != job.get("pages_done"):
                            self._mark(job, **progress)
                    self.stop.wait(.35)
                if process.returncode:
                    raise ValueError("document_invalid_or_limit")
            finally:
                close_group(process)
            self._check()
            sidecar = read_json(folder / "result.json")
            md_path = folder / "result.md"
            if md_path.stat().st_size + (folder / "result.json").stat().st_size > reservation:
                raise ValueError("private_temporary_limit")
            self.require_space((folder / "result.json").stat().st_size + METADATA_RESERVE)
            published = folder / "publish"
            published.mkdir(mode=0o700)
            markdown_sha = digest(md_path)
            md_path.rename(published / "0.md")
            sidecar["markdown_sha256"] = markdown_sha
            write_json(published / "0.json", sidecar)
            doc = {"id": ident, "job": job["id"], "corpus": job["corpus"], "source": source,
                   "stored": str(path.relative_to(self.root)), "revision": 0, "approved": None,
                   "sidecar_sha256": digest(published / "0.json"), "blocks": len(sidecar["blocks"]),
                   "status": sidecar["status"], "warnings": sidecar["warnings"]}
            write_json(published / "doc.json", doc)
            published.rename(self._doc_path(ident).parent)
        return doc

    def get_document(self, ident):
        path = self._doc_path(ident)
        doc = read_json(path)
        sidecar_path = path.parent / f'{doc["revision"]}.json'
        md = path.parent / f'{doc["revision"]}.md'
        if digest(sidecar_path) != doc["sidecar_sha256"]:
            raise ValueError("sidecar_sha_mismatch")
        sidecar = read_json(sidecar_path)
        if digest(md) != sidecar["markdown_sha256"]:
            raise ValueError("markdown_sha_mismatch")
        if sidecar["source"] != doc["source"]:
            raise ValueError("source_metadata_mismatch")
        verify_private_file(self.root, doc["stored"], doc["source"]["sha256"])
        return doc, sidecar, md

    def review(self, ident, expected, *, edited=None, reviewer="", note="", approve=False, layout=False,
               block_patch=None, confirm_numbers=False, scan_pages=None, repair_pages=None):
        with self.lock:
            self._idle_mutation()
            doc, sidecar, md = self.get_document(ident)
            if type(expected) is not int or expected != doc["revision"]:
                raise ValueError("stale_revision")
            if (not isinstance(reviewer, str) or not 1 <= len(reviewer.strip()) <= 120
                    or not isinstance(note, str) or len(note) > 2000):
                raise ValueError("reviewer_required")
            folder = md.parent
            if (type(layout) is not bool or type(confirm_numbers) is not bool
                    or sum((edited is not None, approve, layout, block_patch is not None, scan_pages is not None, repair_pages is not None)) != 1):
                raise ValueError("review_action_required")
            if sidecar.get("repair_required_pages") and not approve and repair_pages is None:
                raise ValueError("pdf_page_repair_required")
            if edited is not None or layout or block_patch is not None or scan_pages is not None or repair_pages is not None:
                if not note.strip():
                    raise ValueError("invalid_revision")
                self.require_space(8 * 1024**2)
                revision = expected + 1
                details = {}
                coverage = None
                repair_coverage = None
                if repair_pages is not None:
                    blocks, edited, repair_coverage, details = repair_pdf_pages(sidecar, md.read_bytes().decode(),
                        repair_pages, revision, confirm_numbers)
                    method = "page_repair"
                elif scan_pages is not None:
                    blocks, edited, coverage, details = scan_transcription(sidecar, md.read_bytes().decode(),
                        scan_pages, revision, confirm_numbers)
                    method = "scan_transcription"
                elif block_patch is not None:
                    if sidecar.get("scan_coverage"):
                        raise ValueError("scan_retranscription_required")
                    blocks, edited, details = correct_located_pdf(sidecar, block_patch, confirm_numbers)
                    method = "located_correction"
                elif layout:
                    if sidecar.get("scan_coverage"):
                        raise ValueError("scan_retranscription_required")
                    blocks = apply_layout_candidates(sidecar["blocks"], sidecar.get("layout_candidates", []))
                    edited = render_blocks(blocks)
                    method = "layout_permutation"
                else:
                    if not isinstance(edited, str) or not edited.strip() or len(edited.encode()) > 2 * 1024**2:
                        raise ValueError("invalid_revision")
                    previous_text = md.read_bytes().decode()
                    if sidecar.get("scan_coverage"):
                        require_scan_transcription(sidecar,expected,previous_text)
                        boundary=sidecar["scan_coverage"]["base_end"]
                        appendix=previous_text[boundary:].strip()
                        if appendix and appendix in edited:
                            raise ValueError("scan_base_edit_required")
                        previous_text=previous_text[:boundary]
                    if edited == previous_text:
                        raise ValueError("unchanged_correction")
                    if sidecar["source"]["name"].lower().endswith(".pdf"):
                        details["numbers"] = numeric_audit(previous_text, edited, confirm_numbers)
                    blocks = list(markdown_blocks(edited))
                    for i, block in enumerate(blocks):
                        block["id"] = sha256(f"{ident}:{revision}:{i}".encode()).hexdigest()
                        block["revision_range"] = block.pop("original_range")
                    method = "markdown_correction"
                raw = edited.encode()
                if not raw or len(raw) > 2 * 1024**2:
                    raise ValueError("invalid_revision")
                new_md = folder / f"{revision}.md"
                sidecar = {**sidecar, "blocks": blocks, "status": "review_required",
                           "markdown_sha256": sha256(raw).hexdigest(), "parent_markdown_sha256": sidecar["markdown_sha256"],
                           "parent_sidecar_sha256": doc["sidecar_sha256"], "revision": revision,
                           "layout_candidates": [], "scan_coverage": coverage, "page_repair_coverage": repair_coverage,
                           **({"repair_required_pages":[r["page"] for r in repair_coverage["pages"]]} if repair_coverage else {}),
                           "correction": {"reviewer": reviewer, "note": note, "timestamp": time(),
                                          "method": method, **details}}
                new_sidecar = folder / f"{revision}.json"
                side_bytes=json.dumps(sidecar,ensure_ascii=False).encode()
                self.require_space(len(raw)+len(side_bytes)+METADATA_RESERVE)
                staged_md=new_md.with_suffix(".tmp")
                staged_md.write_bytes(raw)
                staged_md.replace(new_md)
                write_json(new_sidecar, sidecar)
                doc.update(revision=revision, sidecar_sha256=digest(new_sidecar), approved=None,
                           status="review_required", blocks=len(blocks))
            elif approve:
                self.require_space(METADATA_RESERVE)
                method = sidecar.get("correction", {}).get("method")
                full_manual = expected > 0 and method in (None, "markdown_correction", "page_repair")
                located = expected > 0 and method == "located_correction"
                require_scan_transcription(sidecar, expected, md.read_bytes().decode())
                if "unreadable_parts_require_review" in sidecar["warnings"] and not full_manual:
                    raise ValueError("unreadable_parts_correction_required")
                if "office_math_requires_review" in sidecar["warnings"] and (
                        not full_manual or has_unconverted_office_math(sidecar["blocks"])):
                    raise ValueError("office_math_correction_required")
                if "pdf_unmapped_glyphs_require_review" in sidecar["warnings"] and (
                        not (full_manual or located)
                        or any(has_unmapped_glyphs(b["text"]) for b in sidecar["blocks"])
                        or (located and any(has_unmapped_glyphs(b["text"])
                                            for b in sidecar.get("excluded_parts", [])))):
                    raise ValueError("pdf_glyph_correction_required")
                if not sidecar["blocks"] or (doc["status"] == "review_required" and not note.strip()):
                    raise ValueError("review_note_required")
                doc.update(approved={"sha256": doc["sidecar_sha256"], "reviewer": reviewer,
                                     "note": note, "timestamp": time()}, status="approved")
            else:
                raise ValueError("review_action_required")
            write_json(self._doc_path(ident), doc)
            return doc

    def build(self, corpus, mode, selection, expected):
        if not self.e5:
            raise ValueError("index_model_unconfigured")
        if mode not in ("append", "replace", "remove") or not isinstance(selection, list) or not selection:
            raise ValueError("explicit_membership_required")
        with self.lock:
            active = next((row.get("active") for row in self.corpora() if row["id"] == corpus), None)
            if active != expected:
                raise ValueError("stale_active_version")
            path = self.root / "memberships" / f"{active}.json" if active else None
            current = read_json(path) if path and path.exists() else {}
            selected = {identifier(value) for value in selection}
            if mode != "replace" and active and not current:
                raise ValueError("legacy_seed_requires_explicit_replace")
            if mode == "remove" and not selected <= current.keys():
                raise ValueError("remove_not_in_active")
            items = {} if mode == "replace" else dict(current)
            if mode == "remove":
                items = {key: value for key, value in items.items() if key not in selected}
            else:
                for value in selected:
                    doc, sidecar, md = self.get_document(value)
                    require_scan_transcription(sidecar, doc["revision"], md.read_bytes().decode())
                    if doc["corpus"] != corpus or not doc["approved"] or not sidecar["blocks"]:
                        raise ValueError("document_not_approved")
                    items[value] = {"revision": doc["revision"], "sha256": doc["approved"]["sha256"]}
            if not items:
                raise ValueError("empty_or_unchanged_membership")
            if items == current:
                from knowledge_versions import active_dense_index
                from table_context import role, LEGACY
                previous = active_dense_index(self.db, corpus) if active and mode == "replace" else None
                if previous is None or not any(role(c) == LEGACY for c in previous.chunks):
                    raise ValueError("empty_or_unchanged_membership")
            if self.closed or self.current is not None:
                raise ValueError("factory_busy")
            self.require_space(METADATA_RESERVE)
            job = self._new_job(corpus, "index", phase="pending", mode=mode, membership=items, expected=expected)
            return self._launch(job, "building", self._index)

    def _index(self, job):
        from knowledge import normalize_persian
        from knowledge_dense import build_prepared_index
        from knowledge_snapshot import save_dense_snapshot
        from knowledge_sparse import build_sparse_index, save_sparse_index
        from knowledge_versions import active_dense_index, stage_version
        from local_rag import Chunk, chunk_spans, normalize

        prepared, lineage, seen_sources = [], {}, set()
        table_ids = set()
        for ident, ref in sorted(job["membership"].items()):
            self._check()
            path = self._doc_path(ident)
            data = path.parent / f'{ref["revision"]}.json'
            if digest(data) != ref["sha256"]:
                raise ValueError("sidecar_sha_mismatch")
            sidecar = read_json(data)
            doc = read_json(path)
            source = sidecar["source"]
            if doc["corpus"] != job["corpus"] or source != doc["source"]:
                raise ValueError("source_metadata_mismatch")
            verify_private_file(self.root, doc["stored"], source["sha256"])
            pinned_md = path.parent / f'{ref["revision"]}.md'
            if digest(pinned_md) != sidecar["markdown_sha256"]:
                raise ValueError("markdown_sha_mismatch")
            require_scan_transcription(sidecar, ref["revision"], pinned_md.read_bytes().decode())
            name = source_name(source, seen_sources)
            lineage[name] = name
            before = len(prepared)
            for n, block in enumerate(sidecar["blocks"], 1):
                self._check()
                text = block["text"]
                spans = [(0, len(text))] if block["type"] in ("table", "formula", "code") or "$" in text else chunk_spans(text, 320, 48)
                offset = (block.get("original_range") or block.get("revision_range") or [0])[0]
                for start, end in spans:
                    quote = text[start:end]
                    text_for_search = normalize_persian(quote, "persian.v2").text
                    if not text_for_search:
                        continue
                    part = block["part"] + (f':review:{ref["revision"]}' if ref["revision"] else "")
                    if block.get("manual_scan_transcription") or block.get("manual_page_repair"):
                        pass  # explicit page-only locator, no native box
                    elif block.get("located_correction"):
                        part += ":located-correction"
                    elif block.get("original_range") is None and block.get("revision_range") is None:
                        part += ":derived-markdown"
                    cid = sha256(f"{job['corpus']}:{ident}:{ref['revision']}:{block['id']}:{start}:{end}".encode()).hexdigest()
                    box = block.get("bbox")
                    chunk = Chunk(cid, name, source["sha256"], n, offset + start, offset + end, quote,
                                  part, sidecar["parser"], tuple(box) if box else None)
                    prepared.append((chunk, replace(chunk, quote=text_for_search)))
                    if block["type"] == "table":
                        table_ids.add(cid)
            if len(prepared) == before:
                raise ValueError("empty_document")
        if not prepared:
            raise ValueError("empty_knowledge")
        self._check()
        if self.embedder is None:
            self._mark(job, step="loading_model", chunks=len(prepared))
            self.embedder = self.loader()
        self._mark(job, step="validating_token_lengths", chunks=len(prepared))
        expanded, split_tables = [], 0
        for chunk, copy in prepared:
            self._check()
            if chunk.id not in table_ids:
                expanded.append((chunk, copy))
                continue
            spans = table_passage_spans(self.embedder, chunk.quote, check=self._check)
            if spans == [(0, len(chunk.quote))]:
                expanded.append((chunk, copy))
                continue
            split_tables += 1
            from table_context import individual_row_spans
            for lo, hi, suffix in individual_row_spans(chunk.quote):
                self._check()
                quote = chunk.quote[lo:hi]
                identity = sha256(f"{chunk.id}:table-individual.v1:{lo}:{hi}:{suffix}".encode()).hexdigest()
                piece = replace(chunk, id=identity, start=chunk.start + lo,
                                end=chunk.start + hi, quote=quote,
                                part=chunk.part + suffix)
                expanded.append((piece, replace(piece, quote=normalize_persian(quote, "persian.v2").text)))
        prepared = expanded
        self._mark(job, step="validating_token_lengths", chunks=len(prepared), split_tables=split_tables)
        check_embedding_limits(self.embedder, ("passage: " + normalize(copy.quote) for _, copy in prepared),
                               check=self._check)
        previous = active_dense_index(self.db, job["corpus"]) if self.db.exists() else None
        if previous is not None and (previous.manifest["schema_version"] != "part-membership.v1"
                                     or previous.manifest["normalization"] != "persian.v2"):
            previous = None

        # Reserve a conservative amount for checkpoint vectors/SQLite and
        # duplicated snapshot staging before starting any expensive encoding.
        # The exact staged artifact sizes are checked again before publication.
        estimate=sum(len(c.quote.encode())+len(c.source.encode())+len((c.part or "").encode())+4096
                     for c,_ in prepared)
        self.require_space(estimate*3+8*1024**2)

        def progress(fields):
            self._check()
            self.require_space(METADATA_RESERVE)
            self._mark(job, step="embedding", **fields)

        directory = self._job_path(job["id"]).parent
        dense = build_prepared_index(self.embedder, self.e5.name, job["corpus"], prepared, previous,
                                     schema="part-membership.v1", normalization="persian.v2", progress=progress,
                                     checkpoint=self.root / "embedding.sqlite3")
        self._check()
        active = next((row.get("active") for row in self.corpora() if row["id"] == job["corpus"]), None)
        if active != job["expected"]:
            raise ValueError("stale_active_version")
        self._mark(job, phase="staging", step="publishing_draft")
        with TemporaryDirectory(prefix=".work-", dir=directory) as temp:
            d, s = Path(temp) / "dense.zip", Path(temp) / "sparse.json"
            self.require_space(estimate*2+8*1024**2)
            a = save_dense_snapshot(dense, d)
            self.require_space(estimate+METADATA_RESERVE)
            b = save_sparse_index(build_sparse_index(dense), s)
            self.require_space(d.stat().st_size+s.stat().st_size+8*1024**2)
            draft = stage_version(self.db, self.root / "artifacts", d, s, revision=self.e5.name,
                                  dense_sha=a, sparse_sha=b, source_lineage=lineage)
        write_json(self.root / "memberships" / f'{draft["id"]}.json', job["membership"])
        return {"phase": "staged", "draft": draft}

    def witness_detail(self, corpus, version, chunk_id):
        """Read the exact reviewed block pinned to this active witness; no model."""
        from knowledge_versions import active_witness, active_epoch
        from local_rag import chunk_spans
        from table_context import role, HEADER, ROW, LEGACY, individual_row_spans
        corpus = corpus_id(corpus)
        version, chunk_id = identifier(version), identifier(chunk_id)
        if not self.db.exists():
            raise LookupError("witness_not_found")
        with self.lock:
            if self.closed:
                raise ValueError("factory_busy")
            chunk, epoch = active_witness(self.db, corpus, version, chunk_id)
            path = self.root / "memberships" / f"{version}.json"
            if not path.is_file():
                raise LookupError("witness_provenance_unavailable")
            membership = read_json(path)
            if not any(j["kind"] == "index" and j["phase"] == "staged"
                       and j["corpus"] == corpus and j.get("draft", {}).get("id") == version
                       and j.get("membership") == membership for j in self.recent()):
                raise ValueError("witness_membership_mismatch")
            matches, seen = [], set()
            for ident, ref in sorted(membership.items()):
                doc_path = self._doc_path(ident)
                doc = read_json(doc_path)
                if doc["corpus"] != corpus or doc["id"] != ident:
                    raise ValueError("witness_membership_mismatch")
                name = source_name(doc["source"], seen)
                if name == chunk.source and doc["source"]["sha256"] == chunk.sha256:
                    matches.append((ident, ref, doc, doc_path.parent))
            if len(matches) != 1:
                raise ValueError("witness_source_mismatch")
            ident, ref, doc, folder = matches[0]
            revision = ref["revision"]
            if type(revision) is not int or revision < 0:
                raise ValueError("witness_revision_mismatch")
            side_path = folder / f"{revision}.json"
            md_path = folder / f"{revision}.md"
            side = read_json(verify_private_file(self.root, side_path.relative_to(self.root), ref["sha256"]))
            md = verify_private_file(self.root, md_path.relative_to(self.root), side["markdown_sha256"])
            if side["source"] != doc["source"] or chunk.extractor != side["parser"]:
                raise ValueError("witness_source_mismatch")
            verify_private_file(self.root, doc["stored"], chunk.sha256)
            require_scan_transcription(side, revision, md.read_bytes().decode())
            if type(chunk.line) is not int or not 1 <= chunk.line <= len(side["blocks"]):
                raise ValueError("witness_locator_mismatch")
            block = side["blocks"][chunk.line - 1]
            text = block["text"]
            offset = (block.get("original_range") or block.get("revision_range") or [0])[0]
            lo, hi = chunk.start-offset, chunk.end-offset
            if not 0 <= lo < hi <= len(text) or text[lo:hi] != chunk.quote:
                raise ValueError("witness_locator_mismatch")
            part = block["part"] + (f":review:{revision}" if revision else "")
            if block.get("manual_scan_transcription") or block.get("manual_page_repair"):
                pass
            elif block.get("located_correction"):
                part += ":located-correction"
            elif block.get("original_range") is None and block.get("revision_range") is None:
                part += ":derived-markdown"
            box = tuple(block["bbox"]) if block.get("bbox") else None
            if box != chunk.part_bbox:
                raise ValueError("witness_locator_mismatch")
            def base_id(start, end):
                return sha256(f"{corpus}:{ident}:{revision}:{block['id']}:{start}:{end}".encode()).hexdigest()
            suffix = role(chunk)
            if suffix == LEGACY:
                raise LookupError("witness_provenance_unavailable")
            if suffix in (HEADER, ROW):
                if block["type"] != "table" or (lo, hi, suffix) not in individual_row_spans(text):
                    raise ValueError("witness_locator_mismatch")
                expected = sha256(f"{base_id(0,len(text))}:table-individual.v1:{lo}:{hi}:{suffix}".encode()).hexdigest()
                part += suffix
            else:
                spans = [(0,len(text))] if block["type"] in ("table","formula","code") or "$" in text else chunk_spans(text,320,48)
                if (lo,hi) not in spans:
                    raise ValueError("witness_locator_mismatch")
                expected = base_id(lo,hi)
            if expected != chunk.id or part != chunk.part:
                raise ValueError("witness_locator_mismatch")
            with closing(sqlite3.connect(self.db.resolve().as_uri()+"?mode=ro",uri=True)) as db:
                if active_epoch(db,corpus) != epoch:
                    raise LookupError("witness_version_not_active")
            return {"document_id":ident,"source":chunk.source,"source_sha256":chunk.sha256,
                    "version":version,"chunk_id":chunk.id,"revision":revision,
                    "current_revision":doc["revision"],"part":part,"start":chunk.start,"end":chunk.end,
                    "page":block.get("page") if Path(doc["source"]["name"]).suffix.lower()==".pdf" else None,
                    "bbox":box,"before":text[:lo],"quote":chunk.quote,"after":text[hi:],
                    "offset_basis":"original" if block.get("original_range") is not None else
                        "reviewed_markdown" if block.get("revision_range") is not None else "derived_block"}

    def witness_pdf_preview(self,corpus,version,chunk_id):
        detail=self.witness_detail(corpus,version,chunk_id)
        if not detail["page"]:
            raise LookupError("witness_pdf_page_unavailable")
        raw=self.pdf_page_preview(detail["document_id"],detail["page"])
        if self.witness_detail(corpus,version,chunk_id)!=detail:
            raise LookupError("witness_version_not_active")
        return raw

    def pdf_page_preview(self,ident,number):
        """One user-requested page from the hash-verified immutable original."""
        from factory_preview import MAX_PNG,PNG
        if type(number) is not int or not 1<=number<=10000:
            raise ValueError("pdf_preview_page_unavailable")
        with self.lock:
            if self.closed or self.current is not None:
                raise ValueError("factory_busy")
            doc,_,_=self.get_document(ident)
            if Path(doc["source"]["name"]).suffix.lower()!=".pdf":
                raise ValueError("pdf_preview_requires_pdf")
            original=verify_private_file(self.root,doc["stored"],doc["source"]["sha256"])
            self.require_space(MAX_PNG + METADATA_RESERVE)
            self.stop.clear()
            with self.work(),TemporaryDirectory(prefix=".preview-",dir=self.root) as temp:
                self._check()
                target=Path(temp)/"page.png"
                process=subprocess.Popen([sys.executable,"-B",str(ROOT/"factory_preview.py"),
                    str(original),str(number),str(target)],start_new_session=True,
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                try:
                    deadline=monotonic()+15
                    while process.poll() is None:
                        self._check(process.pid)
                        if monotonic()>deadline:
                            raise ValueError("pdf_preview_timeout")
                        self.stop.wait(.05)
                    if process.returncode==2:
                        raise ValueError("pdf_preview_page_unavailable")
                    if process.returncode or not target.is_file() or target.stat().st_size>MAX_PNG:
                        raise ValueError("pdf_preview_failed")
                    data=target.read_bytes()
                    if not data.startswith(PNG):
                        raise ValueError("pdf_preview_failed")
                    # Recheck source identity after rendering. No preview cached.
                    verify_private_file(self.root,doc["stored"],doc["source"]["sha256"])
                    return data
                finally:
                    close_group(process)

    def search_evidence(self, corpus, question, mode="sparse", top_k=5):
        """Explicit local evidence search; never call a generator or fall back."""
        from knowledge_versions import search_active
        from knowledge import normalize_persian

        corpus = corpus_id(corpus)
        if (not isinstance(question, str) or len(question) > 1024
                or not normalize_persian(question, "persian.v2").text):
            raise ValueError("invalid_question")
        if mode not in ("sparse", "dense", "hybrid", "reranked"):
            raise ValueError("invalid_retrieval_mode")
        if type(top_k) is not int or not 1 <= top_k <= 10:
            raise ValueError("invalid_retrieval_limit")
        if not self.db.exists():
            raise LookupError("active corpus unavailable")
        if mode == "reranked" and not self.reranker:
            raise ValueError("reranker_unconfigured")
        if mode == "sparse":
            return search_active(self.db, corpus, question, top_k, mode=mode)
        if not self.e5:
            raise ValueError("index_model_unconfigured")
        # Serialize model load and inference against Factory worker startup.
        # A long index job is not silently interrupted, and no fallback occurs.
        with self.lock:
            if self.closed or self.current is not None:
                raise ValueError("factory_busy")
            self.stop.clear()
            if not any(row["id"] == corpus and row.get("active") for row in self.corpora()):
                raise LookupError("active corpus unavailable")
            with self.work():
                self._check()
                if self.embedder is None:
                    self.embedder = self.loader()
                if mode == "reranked" and self.score_pairs is None:
                    from knowledge_rerank import load_reranker
                    self.score_pairs = (self.reranker_loader or load_reranker)(self.reranker)
                result = search_active(self.db, corpus, question, top_k, mode=mode,
                                       score_pairs=self.score_pairs if mode == "reranked" else None,
                                       embedder=self.embedder, revision=self.e5.name,
                                       validate_query=lambda model, q, policy:
                                           check_query_limits(model, q, policy, check=self._check))
                self._check()
                return result

    def activation_guard(self, ident, expected, rollback):
        """Factory drafts may only be confirmed against their recorded build base."""
        with closing(sqlite3.connect(self.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT dense FROM knowledge_versions_v1 WHERE id=?", (ident,)).fetchone()
        if row is None:
            raise ValueError("unknown_staged_version")
        # Preserve the pre-existing public pilot's independent artifact store.
        if Path(row[0]).resolve().parent != (self.root / "artifacts").resolve():
            return
        membership = self.root / "memberships" / f"{identifier(ident)}.json"
        candidates = [job for job in self.recent() if job["kind"] == "index"
                      and job["phase"] == "staged" and job.get("draft", {}).get("id") == ident]
        if not membership.is_file() or not candidates:
            raise ValueError("incomplete_factory_publication")
        saved = read_json(membership)
        if not any(job["membership"] == saved and (rollback or job["expected"] == expected)
                   for job in candidates):
            raise ValueError("stale_active_version")
        # A draft staged before the stricter page guard cannot bypass it.
        for doc_id, ref in saved.items():
            folder=self._doc_path(doc_id).parent
            side_path=folder/f'{ref["revision"]}.json'
            md_path=folder/f'{ref["revision"]}.md'
            if digest(side_path)!=ref["sha256"]:
                raise ValueError("sidecar_sha_mismatch")
            sidecar=read_json(side_path)
            if digest(md_path)!=sidecar["markdown_sha256"]:
                raise ValueError("markdown_sha_mismatch")
            require_scan_transcription(sidecar,ref["revision"],md_path.read_bytes().decode())

    def bundle(self, ident, file):
        with self.lock:
            self._idle_mutation()
            job=self.get(ident)
            # ZIP may use a deleted-on-open temporary file that is invisible
            # to directory accounting. Reserve all uncompressed derivatives
            # plus conservative ZIP/manifest overhead before writing.
            docs=[self.get_document(value) for value in job["documents"]]
            total=sum(md.stat().st_size+len(json.dumps(side,ensure_ascii=False).encode())
                      for _,side,md in docs)
            self.require_space(total+METADATA_RESERVE+len(json.dumps(job,ensure_ascii=False).encode())*2)
            return self._bundle(job,docs,file)

    def _bundle(self,job,docs,file):
        with ZipFile(file, "w", ZIP_DEFLATED) as archive:
            rows = []
            for doc, sidecar, md in docs:
                prefix = doc["id"]
                archive.write(md, f"{prefix}.md")
                archive.writestr(f"{prefix}.json", json.dumps(sidecar, ensure_ascii=False))
                rows.append({"id": prefix, "source": doc["source"], "revision": doc["revision"],
                             "markdown_sha256": sidecar["markdown_sha256"]})
            archive.writestr("manifest.json", json.dumps({"schema": SCHEMA, "documents": rows,
                                                         "rejected": job["rejected"]}, ensure_ascii=False))
