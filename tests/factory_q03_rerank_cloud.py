"""Bounded real cross-encoder ablation on fixed authored DEV. No generation."""
import argparse
from hashlib import sha1, file_digest
import json
from pathlib import Path
import resource
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from factory_e5_cloud import MODEL
from factory_q03_cloud import upload, activate
from factory_q03_retrieval_cloud import TABLE, CASES, row_match
from factory_jobs import FactoryJobs
from knowledge_versions import active_dense_index, search_active
from knowledge_rerank import (RERANK_REPO, RERANK_REVISION, RERANK_FILES, WEIGHT_SHA,
                              load_reranker, rerank, table_passage_for)

def download(target):
    from huggingface_hub import HfApi, snapshot_download
    info = HfApi().model_info(RERANK_REPO, revision=RERANK_REVISION, files_metadata=True, token=False)
    assert info.sha == RERANK_REVISION and info.card_data.license == "apache-2.0"
    files = {f.rfilename:f for f in info.siblings if f.rfilename in RERANK_FILES}
    assert set(files)==RERANK_FILES and sum(f.size for f in files.values())<550*1024**2
    assert files["model.safetensors"].lfs.sha256==WEIGHT_SHA
    path=target/RERANK_REVISION
    snapshot_download(RERANK_REPO, revision=RERANK_REVISION, token=False,
                      allow_patterns=sorted(files), local_dir=path, max_workers=2)
    pins=[]
    for name,item in sorted(files.items()):
        p=path/name
        assert p.stat().st_size==item.size
        with p.open("rb") as stream:
            digest=file_digest(stream,"sha256").hexdigest()
        if item.lfs:
            assert digest==item.lfs.sha256
        else:
            assert sha1(b"blob "+str(item.size).encode()+b"\0"+p.read_bytes()).hexdigest()==item.blob_id
        pins.append(digest+"  "+name)
    (target/"pins.txt").write_text("\n".join(pins)+"\n")
    print(json.dumps({"reranker_revision":RERANK_REVISION,"bytes":sum(f.size for f in files.values()),"pins":pins}))

def run(target, cross, receipt):
    begin=perf_counter()
    pins=(cross/"pins.txt").read_text()
    assert pins == (Path(__file__).resolve().parents[1]/"docs/m00/reranker-snapshot.sha256").read_text()
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        service=FactoryJobs(root/"factory",root/"db.sqlite3",e5=target/MODEL["revision"],
                 reranker=cross/RERANK_REVISION)
        try:
            service.create_corpus("materials","Authored materials")
            docs=upload(service,"materials",{"materials.csv":TABLE,
                "distractor.md":"## داده ساختگی\n\nمس و آهن و نقره در نمونه دیگر بررسی شدند. عدد 1085 در این متن فشار آزمایشی است.\n",
                "notes.txt":"نمونه ساختگی 80 و نمونه ساختگی 95 در این یادداشت فقط شناسه آزمایش هستند.\n"})
            version, staged, stage_seconds=activate(service,"materials",docs,None)
            dense=active_dense_index(service.db,"materials")
            results=[]
            for q,*target_row in CASES:
                gold,=(c for c in dense.chunks if c.source=="materials.csv" and row_match(c.quote,tuple(target_row)))
                t=perf_counter()
                v,pool=search_active(service.db,"materials",q,20,embedder=service.embedder,revision=MODEL["revision"])
                base_s=perf_counter()-t
                assert v==version
                if service.score_pairs is None:
                    t=perf_counter()
                    service.score_pairs=load_reranker(service.reranker)
                    load_s=perf_counter()-t
                t=perf_counter()
                raw=rerank(q,pool,service.score_pairs,3)
                raw_s=perf_counter()-t
                t=perf_counter()
                v,enhanced=service.search_evidence("materials",q,"reranked",3)
                enhanced_s=perf_counter()-t
                assert v==version
                # Same pool, independently confirm exact ranking of integrated path.
                expected=rerank(q,pool,service.score_pairs,3,passage_for=table_passage_for(dense.chunks))
                assert [c.id for c,_ in expected]==[c.id for c,_ in enhanced]
                assert all(c in [x for x,_ in pool] for c,_ in raw+enhanced)
                def rank(hits):
                    return next((i for i,(c,_) in enumerate(hits,1) if c==gold),None)
                results.append({"pool_rank":rank(pool),"hybrid_rank":rank(pool[:3]),
                    "raw_rank":rank(raw),"header_rank":rank(enhanced),
                    "hybrid_seconds":base_s,"raw_rerank_seconds":raw_s,
                    "header_path_seconds":enhanced_s})
            result={"scope":"authored DEV only, fixed pool 20; raw versus linked header scorer",
                    "members":len(dense.chunks),"cases":results,"pins":pins.splitlines(),
                    "reranker_revision":RERANK_REVISION,"load_seconds":load_s,
                    "stage_seconds":stage_seconds,"elapsed_seconds":perf_counter()-begin,
                    "peak_rss_kib_linux":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
        finally:
            service.close()
    receipt.parent.mkdir(parents=True,exist_ok=True)
    receipt.write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
    print("PASS: real pinned reranker and original locator membership")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["download","run"])
    p.add_argument("--target",type=Path,required=True)
    p.add_argument("--cross",type=Path,required=True)
    p.add_argument("--receipt",type=Path)
    a=p.parse_args()
    if a.action=="download": download(a.cross)
    else: run(a.target,a.cross,a.receipt)
