#!/usr/bin/env python3
"""
benchmark.py - Performance comparison for 2302IT702 Activity-II
AWS EC2 (IaaS) vs Google Cloud App Engine (PaaS)

Sends the same load to the /load endpoint on both deployments, measures
response latency, throughput and how many instances served the traffic,
then draws the comparison graph for Section 5 of the report.

Setup (on your laptop - run it against BOTH clouds from the same machine):
    pip install matplotlib

Usage:
    python benchmark.py \
        --aws http://<EC2-PUBLIC-IP>:8080 \
        --gcp https://<PROJECT-ID>.el.r.appspot.com \
        --deploy-aws 312 --deploy-gcp 148

    --deploy-aws / --deploy-gcp are YOUR stopwatch timings in seconds
    (launch click -> app reachable). Leave them out and that panel is skipped.

Outputs (written next to this script, or to --out):
    performance_graph.png   - the figure for the report
    results_summary.csv     - the numbers behind the figure (put this table in the report)
    results_raw.csv         - every individual request
"""

import argparse
import csv
import re
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

# Matches the text returned by main.py's /load route:
# "CPU Task Completed in 0.1234 seconds on <instance>"
PATTERN = re.compile(r"Completed in ([\d.]+) seconds on (\S+)")

# Chart palette (validated: colorblind-safe pair on a white surface)
AWS_COLOR = "#257de0"   # blue
GCP_COLOR = "#f47230"   # orange
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"


# --------------------------------------------------------------------------- #
# Load test
# --------------------------------------------------------------------------- #
def hit(url, timeout, t_origin):
    """Send one GET request and return a result row."""
    start = time.perf_counter()
    status, body, error = None, "", ""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            status = resp.status
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        status, error = e.code, f"HTTP {e.code}"
    except Exception as e:  # timeout, DNS, TLS, connection refused...
        error = f"{type(e).__name__}: {e}"
    end = time.perf_counter()

    m = PATTERN.search(body)
    return {
        "start_offset_s": round(start - t_origin, 4),
        "latency_ms": round((end - start) * 1000, 2),
        "status": status if status is not None else "ERR",
        "ok": status == 200,
        "server_compute_s": float(m.group(1)) if m else None,
        "instance": m.group(2) if m else "",
        "error": error,
    }


def run_platform(name, base_url, path, n, concurrency, timeout):
    url = base_url.rstrip("/") + path
    print(f"\n[{name}] {url}")

    # 1) First request on its own - shows cold-start / first-byte delay
    t0 = time.perf_counter()
    first = hit(url, timeout, t0)
    print(f"  first request: {first['latency_ms']:.0f} ms  (status {first['status']})"
          + (f"  {first['error']}" if first["error"] else ""))

    # 2) The load test: n requests, `concurrency` at a time
    print(f"  sending {n} requests, {concurrency} concurrent ...", end="", flush=True)
    t_origin = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        rows = list(pool.map(lambda _: hit(url, timeout, t_origin), range(n)))
    wall = time.perf_counter() - t_origin
    print(f" done in {wall:.1f} s")

    for r in rows:
        r["platform"] = name
    return first, rows, wall


def summarise(name, first, rows, wall):
    ok = [r for r in rows if r["ok"]]
    lat = sorted(r["latency_ms"] for r in ok)
    compute = [r["server_compute_s"] for r in ok if r["server_compute_s"] is not None]

    def pct(p):
        if not lat:
            return float("nan")
        if len(lat) == 1:
            return lat[0]
        return statistics.quantiles(lat, n=100, method="inclusive")[p - 1]

    return {
        "platform": name,
        "requests": len(rows),
        "successful": len(ok),
        "errors": len(rows) - len(ok),
        "first_request_ms": first["latency_ms"],
        "mean_ms": round(statistics.mean(lat), 1) if lat else float("nan"),
        "median_ms": round(statistics.median(lat), 1) if lat else float("nan"),
        "p95_ms": round(pct(95), 1),
        "min_ms": lat[0] if lat else float("nan"),
        "max_ms": lat[-1] if lat else float("nan"),
        "throughput_req_per_s": round(len(ok) / wall, 2) if wall > 0 else float("nan"),
        "avg_server_compute_ms": round(statistics.mean(compute) * 1000, 1) if compute else float("nan"),
        "distinct_instances": len({r["instance"] for r in ok if r["instance"]}),
    }


# --------------------------------------------------------------------------- #
# Graph
# --------------------------------------------------------------------------- #
def style_axis(ax, title, ylabel):
    ax.set_title(title, loc="left", fontsize=11, color=TEXT, fontweight="bold", pad=10)
    ax.set_ylabel(ylabel, color=TEXT_2, fontsize=9)
    ax.tick_params(colors=TEXT_2, labelsize=9, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#bbbbbb")


def label_bars(ax, bars, fmt="{:.0f}"):
    for b in bars:
        h = b.get_height()
        if h == h:  # skip NaN
            ax.annotate(fmt.format(h), (b.get_x() + b.get_width() / 2, h),
                        xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontsize=8.5, color=TEXT)


def draw_graph(summaries, rows_by_platform, labels, deploy, n, concurrency, out_png):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = [AWS_COLOR, GCP_COLOR]
    has_deploy = all(v is not None for v in deploy)
    panels = 3 if has_deploy else 2
    widths = [0.7, 1.3, 1.6] if has_deploy else [1.3, 1.6]
    fig, axes = plt.subplots(1, panels, figsize=(15 if has_deploy else 11.5, 4.8),
                             gridspec_kw={"width_ratios": widths})
    fig.patch.set_facecolor("white")
    i = 0

    # Panel A - deployment time (stopwatch)
    if has_deploy:
        ax = axes[i]; i += 1
        bars = ax.bar(labels, deploy, color=colors, width=0.55,
                      edgecolor="white", linewidth=2)
        label_bars(ax, bars, "{:.0f} s")
        style_axis(ax, "Deployment time", "seconds (lower is better)")
        ax.set_ylim(0, max(deploy) * 1.18)

    # Panel B - latency statistics (grouped bars)
    ax = axes[i]; i += 1
    metrics = [("Mean", "mean_ms"), ("Median", "median_ms"), ("p95", "p95_ms")]
    x = range(len(metrics))
    w = 0.36
    for j, (s, c, lab) in enumerate(zip(summaries, colors, labels)):
        vals = [s[k] for _, k in metrics]
        bars = ax.bar([xi + (j - 0.5) * w for xi in x], vals, width=w, color=c,
                      edgecolor="white", linewidth=2, label=lab)
        label_bars(ax, bars)
    ax.set_xticks(list(x), [m for m, _ in metrics])
    style_axis(ax, "Response latency on /load", "milliseconds (lower is better)")
    top = max(s["p95_ms"] for s in summaries if s["p95_ms"] == s["p95_ms"])
    ax.set_ylim(0, top * 1.3)  # headroom for the legend
    ax.legend(frameon=False, fontsize=9, labelcolor=TEXT, loc="upper left")

    # Panel C - every request's latency over the test (shows spikes & scale-out)
    ax = axes[i]
    for rows, c, lab, s in zip(rows_by_platform, colors, labels, summaries):
        ok = sorted((r for r in rows if r["ok"]), key=lambda r: r["start_offset_s"])
        ax.plot([r["start_offset_s"] for r in ok], [r["latency_ms"] for r in ok],
                color=c, linewidth=2, marker="o", markersize=3.5,
                label=f"{lab}  ({s['distinct_instances']} instance"
                      f"{'s' if s['distinct_instances'] != 1 else ''})")
    style_axis(ax, "Latency of each request during the test", "milliseconds")
    ax.set_xlabel("seconds since test start", color=TEXT_2, fontsize=9)
    peak = max((r["latency_ms"] for rows in rows_by_platform for r in rows if r["ok"]), default=1)
    ax.set_ylim(0, peak * 1.3)  # headroom so the legend never covers data
    ax.legend(frameon=False, fontsize=9, labelcolor=TEXT, loc="upper right", ncol=2)

    fig.suptitle("AWS EC2 vs Google Cloud App Engine - performance comparison",
                 x=0.01, y=0.975, ha="left", fontsize=13, color=TEXT, fontweight="bold")
    fig.text(0.01, 0.9,
             f"{n} requests to /load, {concurrency} concurrent, sent from the same client  |  "
             f"measured {datetime.now():%d %b %Y, %H:%M}",
             fontsize=9, color=TEXT_2, ha="left")
    fig.subplots_adjust(left=0.05, right=0.99, bottom=0.12, top=0.78, wspace=0.28)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aws", required=True, help="EC2 base URL, e.g. http://13.233.x.x:8080")
    ap.add_argument("--gcp", required=True, help="App Engine URL, e.g. https://my-proj.el.r.appspot.com")
    ap.add_argument("--path", default="/load", help="endpoint to test (default /load)")
    ap.add_argument("-n", "--requests", type=int, default=100, help="requests per platform (default 100)")
    ap.add_argument("-c", "--concurrency", type=int, default=10, help="parallel requests (default 10)")
    ap.add_argument("--timeout", type=float, default=30, help="per-request timeout in seconds")
    ap.add_argument("--deploy-aws", type=float, help="your measured EC2 deployment time (s)")
    ap.add_argument("--deploy-gcp", type=float, help="your measured App Engine deployment time (s)")
    ap.add_argument("--label-aws", default="AWS EC2", help='e.g. "AWS EC2 (t3.micro)"')
    ap.add_argument("--label-gcp", default="GCP App Engine (F1)")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent), help="output folder")
    a = ap.parse_args()

    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    labels = [a.label_aws, a.label_gcp]

    summaries, all_rows, rows_by_platform = [], [], []
    for name, url in zip(labels, [a.aws, a.gcp]):
        first, rows, wall = run_platform(name, url, a.path, a.requests, a.concurrency, a.timeout)
        s = summarise(name, first, rows, wall)
        summaries.append(s); rows_by_platform.append(rows); all_rows.extend(rows)

    # Console table
    keys = ["successful", "errors", "first_request_ms", "mean_ms", "median_ms", "p95_ms",
            "min_ms", "max_ms", "throughput_req_per_s", "avg_server_compute_ms", "distinct_instances"]
    print("\n" + f"{'Metric':<24}" + "".join(f"{lab:>24}" for lab in labels))
    print("-" * (24 + 24 * len(labels)))
    for k in keys:
        print(f"{k:<24}" + "".join(f"{str(s[k]):>24}" for s in summaries))

    # Hints for common problems
    errs = [r["error"] for r in all_rows if r["error"]]
    if any("CERTIFICATE_VERIFY_FAILED" in e for e in errs):
        print("\n! HTTPS certificate errors. On macOS run 'Install Certificates.command' "
              "from your Python folder, then retry.")
    if errs:
        print(f"\n! {len(errs)} failed request(s). First error: {errs[0]}")
    dead = [s["platform"] for s in summaries if s["successful"] == 0]
    if dead:
        raise SystemExit(f"\nNo successful requests to: {', '.join(dead)}. "
                         "Check the URL and that the app is running, then re-run. (No graph drawn.)")

    # Files
    with open(out / "results_summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summaries[0].keys()))
        w.writeheader(); w.writerows(summaries)
    with open(out / "results_raw.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["platform", "start_offset_s", "latency_ms", "status",
                                          "ok", "server_compute_s", "instance", "error"])
        w.writeheader(); w.writerows(all_rows)

    draw_graph(summaries, rows_by_platform, labels, [a.deploy_aws, a.deploy_gcp],
               a.requests, a.concurrency, out / "performance_graph.png")
    print(f"\nSaved: {out / 'performance_graph.png'}\n       {out / 'results_summary.csv'}\n"
          f"       {out / 'results_raw.csv'}")


if __name__ == "__main__":
    main()
