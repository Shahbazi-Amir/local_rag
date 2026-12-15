"""Serial capacity sensitivity, not a measured SLA or recommendation."""
import argparse
import json
from math import isfinite
from pathlib import Path


def estimate(receipt, daily, hours, factor, utilization, price=None, currency=None):
    if receipt.get("exit") != 0 or receipt.get("new_api_dispatches") != 0:
        raise ValueError("unverified local run")
    smoke=receipt["real_model_smoke"]
    if not smoke["actual_e5_gguf"] or smoke["external_generation"]:
        raise ValueError("not a local real-model run")
    answers=[r["seconds"] for r in smoke["turns"] if r["status"]=="answered"]
    if not answers or any(not isfinite(x) or x<=0 for x in answers):
        raise ValueError("missing valid answer sample")
    if (not all(isfinite(x) for x in (daily,hours,factor,utilization))
            or daily<0 or not 0<hours<=24 or factor<1 or not 0<utilization<1):
        raise ValueError("invalid scenario")
    seconds=max(answers)*factor
    busy=daily*seconds
    available=hours*3600
    result={"scope":"serial workload sensitivity only","run":receipt.get("run_id"),
            "answer_samples":len(answers),"observed_max_seconds":max(answers),
            "assumed_seconds":seconds,"busy_seconds_per_day":busy,
            "serial_busy_fraction":busy/available,
            "within_assumed_utilization":busy<=available*utilization,
            "max_answers_assumed":int(available*utilization/seconds),
            "observed_peak_child_rss_kib":receipt["peak_child_rss_kib"],
            "target_p95":"NOT_MEASURED","concurrent_throughput":"NOT_MEASURED",
            "aggregate_rss":"NOT_MEASURED","target_acceptance":False,"cost":"NOT_PROVIDED"}
    if price is not None:
        if not isfinite(price) or price<0 or not currency:
            raise ValueError("invalid price or missing currency")
        result["cost"]={"monthly_server_only":price,"currency":currency,
                        "assumption_days":30,"server_only_per_answer":price/(daily*30) if daily else None,
                        "excludes":"storage,backup,tax,network,API,operator"}
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--receipt",type=Path,required=True)
    for name in ("daily","hours","factor","utilization"):
        p.add_argument("--"+name,type=float,required=True)
    p.add_argument("--price",type=float)
    p.add_argument("--currency")
    a=p.parse_args()
    print(json.dumps(estimate(json.loads(a.receipt.read_text()),a.daily,a.hours,a.factor,a.utilization,a.price,a.currency),indent=2))
