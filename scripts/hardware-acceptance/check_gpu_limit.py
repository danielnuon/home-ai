"""25.4 'GPU memory limit': is the default GPU working set big enough for the 42GB pool (64GB Mac, decision 95)?

Usage: python3 check_gpu_limit.py [--pool-gb 42]
"""
import argparse

from common import device_info, record

GB = 1024 ** 3

ap = argparse.ArgumentParser()
ap.add_argument("--pool-gb", type=float, default=42.0)
args = ap.parse_args()

info = device_info()
limit = info.get("max_recommended_working_set_size", 0) / GB
needed = args.pool_gb + 1
record("check_gpu_limit", {
    "memory_gb": round(info.get("memory_size", 0) / GB, 1),
    "max_recommended_working_set_gb": round(limit, 1),
    "pool_gb": args.pool_gb,
    "pass": limit >= needed,
    "note": "pass: no wired-limit job needed" if limit >= needed
            else "fail: test the iogpu.wired_limit_mb boot job (spec 8.4)",
})
