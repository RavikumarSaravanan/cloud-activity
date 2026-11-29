"""
Inter-Cloud Deployment Demo - 2302IT702 Cloud Computing, Activity II
One file, deployed unchanged on AWS EC2 (IaaS, gunicorn) and Render (PaaS).

Routes
  /        the activity presentation website (live demo + live comparison)
  /load    CPU benchmark, plain text (the comparison and benchmark.py read this)
  /health  JSON with platform and instance details

Edit CONFIG below, then redeploy both copies.
"""
from flask import Flask, jsonify, render_template_string, request
from functools import lru_cache
import math
import os
import platform as _platform
import socket
import time
import urllib.request
from datetime import datetime, timezone

app = Flask(__name__)

# --------------------------------------------------------------------------- #
# CONFIG - fill these in (leave "" or None if you don't know yet)
# --------------------------------------------------------------------------- #
CONFIG = {
    "student": "RAVIKUMAR S ( 8208E23ITR095 )",
    "aws_url": "http://16.170.206.226:8080",    # your EC2 site
    "render_url": "https://cloud-activity-j3wq.onrender.com/",                           # e.g. "https://cloud-activity.onrender.com"
    "ec2_type": "t3.micro",                     # the instance type you launched
    "aws_region": "",                           # leave blank: the EC2 copy reads it itself
    "render_region": "Singapore",               # the region you pick on Render
    "render_plan": "Free (512 MB RAM, 0.1 CPU)",
    "deploy_time_aws_s": None,                  # your stopwatch time, seconds
    "deploy_time_render_s": None,
}

ON_RENDER = "RENDER_SERVICE_ID" in os.environ or "RENDER_INSTANCE_ID" in os.environ
# The tag /load reports: Render's instance ID, or the EC2 hostname
INSTANCE = os.environ.get("RENDER_INSTANCE_ID") or socket.gethostname()
STARTED = datetime.now(timezone.utc)


# --------------------------------------------------------------------------- #
# Platform details (looked up once per worker, never inside /load)
# --------------------------------------------------------------------------- #
def _aws_metadata():
    """EC2 instance metadata (IMDSv2). Returns {} when not on EC2."""
    base = "http://169.254.169.254/latest"
    try:
        token_req = urllib.request.Request(
            base + "/api/token", method="PUT",
            headers={"X-aws-ec2-metadata-token-ttl-seconds": "300"})
        token = urllib.request.urlopen(token_req, timeout=0.5).read().decode()

        def get(path):
            r = urllib.request.Request(f"{base}/meta-data/{path}",
                                       headers={"X-aws-ec2-metadata-token": token})
            return urllib.request.urlopen(r, timeout=0.5).read().decode()

        return {
            "instance_id": get("instance-id"),
            "instance_type": get("instance-type"),
            "region": get("placement/region"),
            "zone": get("placement/availability-zone"),
        }
    except Exception:
        return {}


@lru_cache(maxsize=1)
def platform_info():
    py = _platform.python_version()
    if ON_RENDER:
        commit = os.environ.get("RENDER_GIT_COMMIT", "")[:7]
        branch = os.environ.get("RENDER_GIT_BRANCH", "")
        return {
            "platform": "Render",
            "short": "Render",
            "model": "PaaS",
            "key": "paas",
            "instance_id": INSTANCE,
            "facts": [
                ("Platform", "Render web service"),
                ("Service model", "Platform as a Service (PaaS)"),
                ("Service name", os.environ.get("RENDER_SERVICE_NAME", "unknown")),
                ("Instance type", CONFIG["render_plan"] or "unknown"),
                ("Region", CONFIG["render_region"] or "unknown"),
                ("Deployed from Git", " ".join(x for x in [os.environ.get("RENDER_GIT_REPO_SLUG", ""),
                                                          branch and f"({branch}{', ' + commit if commit else ''})"] if x) or "unknown"),
                ("Runtime", f"Python {py} with gunicorn, built by Render"),
            ],
        }

    meta = _aws_metadata()
    on_ec2 = bool(meta)
    return {
        "platform": "AWS EC2" if on_ec2 else "Local machine",
        "short": "EC2" if on_ec2 else "Local",
        "model": "IaaS",
        "key": "aws",
        "instance_id": meta.get("instance_id", INSTANCE),
        "facts": [
            ("Platform", "Amazon Web Services EC2" if on_ec2 else "Local machine (not on EC2)"),
            ("Service model", "Infrastructure as a Service (IaaS)"),
            ("Instance type", meta.get("instance_type", "unknown")),
            ("Region", meta.get("region", "unknown")),
            ("Availability zone", meta.get("zone", "unknown")),
            ("Hostname", socket.gethostname()),
            ("Runtime", f"Python {py} on {_platform.system()} with gunicorn"),
        ],
        "live_type": meta.get("instance_type"),
        "live_region": meta.get("region"),
    }


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #
@app.after_request
def allow_cross_cloud(resp):
    # Lets the page on one cloud measure the other cloud from the browser
    if request.path in ("/load", "/health"):
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/")
def home():
    info = platform_info()
    cfg = dict(CONFIG)
    if info["key"] == "aws" and info.get("live_type"):
        cfg["ec2_type"] = info["live_type"]
    if info["key"] == "aws" and info.get("live_region") and not cfg["aws_region"]:
        cfg["aws_region"] = info["live_region"]
    return render_template_string(PAGE, info=info, cfg=cfg, serve_tag=INSTANCE,
                                  started=STARTED.isoformat())


@app.route("/load")
def cpu_load():
    start = time.time()
    # Simulate CPU computation for benchmarking
    for i in range(1, 500000):
        math.sqrt(i)
    duration = round(time.time() - start, 4)
    return f"CPU Task Completed in {duration} seconds on {INSTANCE}"


@app.route("/favicon.ico")
def favicon():
    return "", 204


@app.route("/health")
def health():
    info = platform_info()
    return jsonify({
        "status": "ok",
        "platform": info["platform"],
        "service_model": info["model"],
        "instance": info["instance_id"],
        "load_tag": INSTANCE,
        "started_utc": STARTED.isoformat(),
        "uptime_s": round((datetime.now(timezone.utc) - STARTED).total_seconds()),
        "details": dict(info["facts"]),
    })


# --------------------------------------------------------------------------- #
# Page template
# --------------------------------------------------------------------------- #
PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Inter-cloud deployment: AWS EC2 and Render</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@500&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<style>
  :root {
    --sky: #edf2f7; --paper: #ffffff; --ink: #13202f; --ink-2: #536376; --line: #cfd9e4;
    --ok: #1e7f46;
    --aws: #1b64be; --aws-fill: #dcebfc; --aws-chart: #257de0;
    --paas: #b04a17; --paas-fill: #fde6d8; --paas-chart: #f47230;
    --sans: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    --mono: "IBM Plex Mono", ui-monospace, "Cascadia Mono", Consolas, monospace;
    --i0: #1b64be; --i1: #b04a17; --i2: #00806a; --i3: #5a3fd0; --i4: #8a5c00;
  }
  body[data-platform="aws"] { --accent: var(--aws); --accent-fill: var(--aws-fill); }
  body[data-platform="paas"] { --accent: var(--paas); --accent-fill: var(--paas-fill); --i0: #b04a17; --i1: #1b64be; }

  * { box-sizing: border-box; }
  html { -webkit-text-size-adjust: 100%; scroll-behavior: smooth; scroll-padding-top: 4.5rem; }
  @media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; } }
  body { margin: 0; background: var(--sky); color: var(--ink); font: 400 1rem/1.6 var(--sans); }
  a { color: var(--accent); }
  a:focus-visible, button:focus-visible, input:focus-visible, select:focus-visible { outline: 3px solid var(--ink); outline-offset: 2px; }
  code, .mono { font-family: var(--mono); font-weight: 500; }
  .wrap { max-width: 68rem; margin: 0 auto; padding: 0 1.5rem; }

  /* ---- nav ---- */
  nav { position: sticky; top: 0; z-index: 5; background: rgba(237, 242, 247, .94); backdrop-filter: blur(6px); border-bottom: 1px solid var(--line); }
  nav .wrap { display: flex; align-items: center; gap: 1.5rem; min-height: 3.5rem; overflow-x: auto; }
  nav .brand { font-weight: 600; white-space: nowrap; }
  nav ul { list-style: none; display: flex; gap: 1.25rem; margin: 0; padding: 0; }
  nav a { color: var(--ink-2); text-decoration: none; font-size: .9375rem; white-space: nowrap; }
  nav a:hover { color: var(--ink); }

  /* ---- hero ---- */
  header { padding: 4rem 0 0; }
  .course { margin: 0; color: var(--ink-2); font-size: 1.0625rem; }
  h1 { margin: .5rem 0 0; font-size: clamp(2.25rem, 5.4vw, 3.75rem); line-height: 1.08; letter-spacing: -.025em; font-weight: 600; max-width: 52rem; }
  h1 .vs { display: block; color: var(--ink-2); font-weight: 400; }
  .lede { margin: 1.5rem 0 0; max-width: 42rem; font-size: 1.1875rem; color: var(--ink-2); }

  .livebar {
    margin: 2.5rem 0 0; background: var(--accent-fill); border-radius: 1rem;
    padding: 1.25rem 1.5rem; display: grid; gap: .25rem 2rem;
    grid-template-columns: minmax(0, 1fr) auto; align-items: end;
  }
  .livebar p { margin: 0; color: var(--accent); font-weight: 500; }
  .livebar .id { font: 500 clamp(1.5rem, 4vw, 2.5rem)/1.15 var(--mono); color: var(--ink); overflow-wrap: anywhere; letter-spacing: -.02em; }
  .live { display: inline-flex; align-items: center; gap: .5rem; color: var(--ink-2); font-size: .9375rem; white-space: nowrap; }
  .live::before { content: ""; width: .6rem; height: .6rem; border-radius: 50%; background: var(--ok); box-shadow: 0 0 0 3px #d4eedd; }
  .live strong { color: var(--ok); }

  /* ---- sections ---- */
  section { padding: 4.5rem 0 0; }
  h2 { margin: 0; font-size: clamp(1.75rem, 3.2vw, 2.25rem); line-height: 1.15; letter-spacing: -.02em; font-weight: 600; }
  h3 { margin: 0; font-size: 1.25rem; font-weight: 600; letter-spacing: -.01em; }
  .intro { margin: .75rem 0 0; max-width: 44rem; color: var(--ink-2); font-size: 1.0625rem; }
  .panel { background: var(--paper); border: 1px solid var(--line); border-radius: 1rem; padding: 1.75rem; }
  .two { display: grid; gap: 1.25rem; grid-template-columns: repeat(auto-fit, minmax(19rem, 1fr)); margin-top: 1.75rem; }

  /* objective list */
  .goals { margin: 1.5rem 0 0; padding: 0; list-style: none; display: grid; gap: 1rem 2rem; grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr)); }
  .goals li { border-top: 1px solid var(--line); padding-top: .75rem; }
  .goals b { display: block; font-weight: 600; }
  .goals span { color: var(--ink-2); }

  /* ---- responsibility stack (the centrepiece) ---- */
  .stacks { margin-top: 2rem; display: grid; gap: 2rem; grid-template-columns: repeat(auto-fit, minmax(19rem, 1fr)); }
  .stack h3 { display: flex; align-items: baseline; gap: .6rem; flex-wrap: wrap; }
  .stack h3 small { font-size: .9375rem; color: var(--ink-2); font-weight: 400; }
  .layers { list-style: none; margin: 1rem 0 0; padding: 0; display: grid; gap: 4px; }
  .layer { display: flex; justify-content: space-between; gap: 1rem; align-items: center; padding: .8rem 1rem; border-radius: .5rem; font-weight: 500; }
  .layer em { font-style: normal; font-size: .875rem; font-weight: 500; white-space: nowrap; }
  .layer.you { color: #fff; }
  .layer.you em { color: rgba(255,255,255,.85); }
  .stack.aws .layer.you { background: var(--aws); }
  .stack.paas .layer.you { background: var(--paas); }
  .layer.cloud { color: var(--ink-2); background: repeating-linear-gradient(135deg, #e3e9f0 0 6px, #d9e1ea 6px 12px); }
  .layer.cloud em { color: var(--ink-2); }
  .stack .note { margin: .9rem 0 0; color: var(--ink-2); font-size: .9375rem; }
  .key { margin-top: 1.5rem; display: flex; gap: 1.5rem; flex-wrap: wrap; font-size: .9375rem; color: var(--ink-2); }
  .key span { display: inline-flex; align-items: center; gap: .5rem; }
  .sw { width: 1.1rem; height: 1.1rem; border-radius: .25rem; display: inline-block; }
  .sw.you { background: linear-gradient(90deg, var(--aws) 50%, var(--paas) 50%); }
  .sw.cloud { background: repeating-linear-gradient(135deg, #e3e9f0 0 4px, #c9d3de 4px 8px); }

  /* ---- deployment steps ---- */
  .steps { margin: 1.25rem 0 0; padding: 0; list-style: none; counter-reset: s; display: grid; gap: 1.1rem; }
  .steps > li { counter-increment: s; display: grid; grid-template-columns: 2rem minmax(0, 1fr); gap: .75rem; }
  .steps > li::before {
    content: counter(s); width: 2rem; height: 2rem; border-radius: 50%; display: grid; place-items: center;
    font-weight: 600; font-size: .9375rem; color: #fff;
  }
  .aws-steps > li::before { background: var(--aws); }
  .paas-steps > li::before { background: var(--paas); }
  .steps b { display: block; font-weight: 600; margin-top: .15rem; }
  .steps p { margin: .15rem 0 0; color: var(--ink-2); font-size: .9375rem; }
  pre { margin: .5rem 0 0; background: #13202f; color: #e8eef5; border-radius: .5rem; padding: .75rem .9rem; white-space: pre-wrap; overflow-wrap: anywhere; font: 500 .8125rem/1.6 var(--mono); }

  /* ---- live demo ---- */
  .facts { margin: 1.75rem 0 0; display: grid; gap: 1.25rem 2rem; grid-template-columns: repeat(auto-fill, minmax(13rem, 1fr)); }
  .facts div { border-top: 1px solid var(--line); padding-top: .6rem; }
  .facts dt { font-size: .875rem; color: var(--ink-2); }
  .facts dd { margin: .1rem 0 0; font-size: 1.0625rem; font-weight: 500; overflow-wrap: anywhere; }
  .actions { margin: 1.25rem 0 0; display: flex; flex-wrap: wrap; gap: .75rem; align-items: end; }
  button {
    font: 600 .9375rem/1 var(--sans); padding: .8rem 1.15rem; border-radius: .6rem;
    border: 1.5px solid var(--accent); background: var(--paper); color: var(--accent); cursor: pointer;
  }
  button.primary { background: var(--accent); color: #fff; }
  button:hover:not(:disabled) { filter: brightness(.94); }
  button:disabled { opacity: .45; cursor: progress; }
  .summary { margin: 1.25rem 0 0; font-size: 1.0625rem; min-height: 1.6em; }
  .tiles { list-style: none; margin: 1rem 0 0; padding: 0; display: grid; gap: .5rem; grid-template-columns: repeat(auto-fill, minmax(7.25rem, 1fr)); }
  .tile { display: flex; align-items: center; gap: .55rem; padding: .55rem .65rem; border: 1px solid var(--line); border-radius: .5rem; background: var(--sky); animation: pop .22s ease-out; }
  .tag { flex: none; width: 1.6rem; height: 1.6rem; border-radius: .4rem; color: #fff; display: grid; place-items: center; font-weight: 600; font-size: .875rem; }
  .tile .ms { font-weight: 500; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .tile.fail { border-color: #e9a3a3; background: #fdf1f1; color: #9b2121; font-size: .875rem; }
  .tiles:empty::before { content: "No requests yet. Results appear here, one tile per request."; color: var(--ink-2); grid-column: 1 / -1; padding: 1.25rem; text-align: center; border: 1.5px dashed var(--line); border-radius: .5rem; }
  .legend { list-style: none; margin: 1rem 0 0; padding: 0; display: grid; gap: .35rem; font-size: .875rem; color: var(--ink-2); }
  .legend li { display: flex; gap: .55rem; align-items: center; }
  .legend .tag { width: 1.25rem; height: 1.25rem; font-size: .75rem; border-radius: .3rem; }
  .legend code { font-size: .8125rem; color: var(--ink); overflow-wrap: anywhere; }

  /* ---- comparison ---- */
  .form { display: grid; gap: 1rem 1.25rem; grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr)); }
  label { display: grid; gap: .3rem; font-size: .875rem; color: var(--ink-2); }
  input, select { font: 400 1rem var(--sans); color: var(--ink); padding: .6rem .7rem; border: 1px solid #b7c4d2; border-radius: .5rem; background: #fff; min-width: 0; }
  .hint { margin: .75rem 0 0; font-size: .875rem; color: var(--ink-2); max-width: 48rem; }
  .notice { margin: 1rem 0 0; padding: .9rem 1rem; border-radius: .6rem; background: #fff6e5; border: 1px solid #f0d08a; color: #6b4a00; font-size: .9375rem; }
  .notice[hidden] { display: none; }
  .progress { margin: 1rem 0 0; color: var(--ink-2); min-height: 1.6em; }
  .charts { margin-top: 1.5rem; display: grid; gap: 1.25rem; grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr)); }
  .chart h3 { font-size: 1.0625rem; }
  .chart .sub { margin: .1rem 0 0; font-size: .875rem; color: var(--ink-2); }
  .chart svg { display: block; width: 100%; height: auto; margin-top: .5rem; }
  .chart .empty { margin-top: .75rem; padding: 2rem 1rem; text-align: center; color: var(--ink-2); border: 1.5px dashed var(--line); border-radius: .5rem; font-size: .9375rem; }
  .serieskey { display: flex; gap: 1.25rem; flex-wrap: wrap; font-size: .875rem; color: var(--ink-2); margin-top: .5rem; }
  .serieskey span { display: inline-flex; align-items: center; gap: .4rem; }
  .serieskey i { width: .9rem; height: .9rem; border-radius: .2rem; display: inline-block; }

  table { border-collapse: collapse; width: 100%; font-size: .9375rem; }
  th, td { text-align: left; padding: .7rem .9rem .7rem 0; border-top: 1px solid var(--line); vertical-align: top; }
  thead th { border-top: 0; font-weight: 600; color: var(--ink); }
  tbody th { font-weight: 500; color: var(--ink-2); width: 22%; }
  td.num { font-variant-numeric: tabular-nums; }
  .th-aws { color: var(--aws); } .th-paas { color: var(--paas); }
  .scroll { overflow-x: auto; }
  .scroll table { min-width: 36rem; }

  /* ---- analysis ---- */
  .points { margin: 1.5rem 0 0; display: grid; gap: 1.5rem 2.5rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 24rem), 1fr)); }
  .points p { margin: .5rem 0 0; color: var(--ink-2); }
  .verdict { margin-top: 1.25rem; display: grid; gap: 1.25rem; grid-template-columns: repeat(auto-fit, minmax(19rem, 1fr)); }
  .verdict .panel { border-top: 5px solid var(--c); }
  .verdict .panel.aws { --c: var(--aws); } .verdict .panel.paas { --c: var(--paas); }
  .verdict ul { margin: .6rem 0 0; padding-left: 1.1rem; color: var(--ink-2); }
  .verdict li { margin-top: .3rem; }

  footer { margin: 5rem 0 0; padding: 1.5rem 0 3rem; border-top: 1px solid var(--line); font-size: .875rem; color: var(--ink-2); }

  @keyframes pop { from { opacity: 0; transform: scale(.92); } to { opacity: 1; transform: none; } }
  @media (prefers-reduced-motion: reduce) { .tile { animation: none; } }
  @media (max-width: 40rem) {
    .wrap { padding: 0 1.1rem; }
    header { padding-top: 2.5rem; }
    section { padding-top: 3.5rem; }
    .panel { padding: 1.25rem; }
    .livebar { grid-template-columns: 1fr; }
  }
  @media print { nav { position: static; } .actions, #compare .form, #compare .actions { display: none; } }
</style>
</head>
<body data-platform="{{ info.key }}">

<nav aria-label="Sections">
  <div class="wrap">
    <span class="brand">2302IT702 Activity II</span>
    <ul>
      <li><a href="#objective">Objective</a></li>
      <li><a href="#architecture">Architecture</a></li>
      <li><a href="#deployment">Deployment</a></li>
      <li><a href="#demo">Live demo</a></li>
      <li><a href="#compare">Comparison</a></li>
      <li><a href="#resources">Resources</a></li>
      <li><a href="#analysis">Analysis</a></li>
    </ul>
  </div>
</nav>

<main class="wrap">

  <header>
    <p class="course">2302IT702 Cloud Computing, Activity II{% if cfg.student %}: {{ cfg.student }}{% endif %}</p>
    <h1>Inter-cloud web app deployment <span class="vs">on AWS EC2 and Render</span></h1>
    <p class="lede">One Flask application, deployed twice: on a virtual machine I manage myself (IaaS) and on a
      managed platform (PaaS). This site is that application. It explains the process, and measures both clouds live.</p>

    <div class="livebar" role="status">
      <div>
        <p>You are viewing the copy running on {{ info.platform }} ({{ info.model }}), served by instance</p>
        <div class="id" id="hero-id" title="{{ info.instance_id }}">{{ info.instance_id }}</div>
      </div>
      <span class="live"><strong>Running</strong> <span id="uptime">since server start</span></span>
    </div>
  </header>

  <!-- ================= Objective ================= -->
  <section id="objective" aria-labelledby="objective-h">
    <h2 id="objective-h">Objective</h2>
    <p class="intro">Deploy the same web application on Amazon Web Services (IaaS) and Render (PaaS), then compare the two on:</p>
    <ul class="goals">
      <li><b>Deployment time</b><span>How long from start to a working public URL.</span></li>
      <li><b>Resource provisioning</b><span>What I had to choose and configure on each platform.</span></li>
      <li><b>Scalability</b><span>How each platform handles more traffic than one instance can serve.</span></li>
      <li><b>Monitoring and performance</b><span>Built-in metrics, and measured response time under the same load.</span></li>
    </ul>
  </section>

  <!-- ================= Architecture ================= -->
  <section id="architecture" aria-labelledby="arch-h">
    <h2 id="arch-h">Who manages what</h2>
    <p class="intro">The real difference between the two deployments is how much of the stack I had to run myself.</p>

    <div class="stacks">
      <div class="stack aws">
        <h3>AWS EC2 <small>Infrastructure as a Service</small></h3>
        <ol class="layers">
          <li class="layer you">Application code (main.py)<em>I manage</em></li>
          <li class="layer you">Python, Flask, gunicorn<em>I manage</em></li>
          <li class="layer you">Scaling and load balancing<em>I manage</em></li>
          <li class="layer you">Ubuntu 24.04 and security patches<em>I manage</em></li>
          <li class="layer you">Instance type and firewall rules<em>I manage</em></li>
          <li class="layer cloud">Virtualisation and hardware<em>AWS manages</em></li>
        </ol>
        <p class="note">I picked the machine ({{ cfg.ec2_type }}), opened port 8080, logged in over SSH and started the server by hand.</p>
      </div>
      <div class="stack paas">
        <h3>Render <small>Platform as a Service</small></h3>
        <ol class="layers">
          <li class="layer you">Application code and start command<em>I manage</em></li>
          <li class="layer cloud">Python runtime, build and install<em>Render manages</em></li>
          <li class="layer cloud">Load balancing and routing<em>Render manages</em></li>
          <li class="layer cloud">Operating system and patches<em>Render manages</em></li>
          <li class="layer cloud">Containers, HTTPS and certificates<em>Render manages</em></li>
          <li class="layer cloud">Servers and hardware<em>Render manages</em></li>
        </ol>
        <p class="note">I uploaded the code to GitHub and filled in one form. Render built it, hosted it and served it over https.</p>
      </div>
    </div>
    <div class="key" aria-hidden="true">
      <span><i class="sw you"></i>Managed by me</span>
      <span><i class="sw cloud"></i>Managed by the cloud provider</span>
    </div>
  </section>

  <!-- ================= Deployment ================= -->
  <section id="deployment" aria-labelledby="dep-h">
    <h2 id="dep-h">Deployment process</h2>
    <p class="intro">Both copies use the same two files: <code>main.py</code> and <code>requirements.txt</code> (Flask, gunicorn).</p>

    <div class="two">
      <div class="panel">
        <h3 class="th-aws">AWS EC2</h3>
        <ol class="steps aws-steps">
          <li><div><b>Launch a virtual machine</b><p>Ubuntu Server 24.04 LTS, {{ cfg.ec2_type }}{% if cfg.aws_region %}, {{ cfg.aws_region }}{% endif %}, with a new key pair.</p></div></li>
          <li><div><b>Open the firewall</b><p>Security group inbound rules: SSH on port 22 and custom TCP on port 8080 from anywhere.</p></div></li>
          <li><div><b>Connect and install Python</b>
            <pre>sudo apt update && sudo apt install -y python3-pip python3-venv
mkdir cloud-activity && cd cloud-activity
python3 -m venv venv && source venv/bin/activate</pre></div></li>
          <li><div><b>Add the code and dependencies</b>
            <pre>nano main.py; nano requirements.txt
pip install -r requirements.txt</pre></div></li>
          <li><div><b>Start the server</b>
            <pre>nohup gunicorn -w 2 -b 0.0.0.0:8080 main:app &gt; app.log 2&gt;&amp;1 &amp;</pre>
            <p>Live at {% if cfg.aws_url %}<a href="{{ cfg.aws_url }}">{{ cfg.aws_url }}</a>{% else %}http://&lt;public-ip&gt;:8080{% endif %} (plain http, no certificate).</p></div></li>
        </ol>
      </div>
      <div class="panel">
        <h3 class="th-paas">Render</h3>
        <ol class="steps paas-steps">
          <li><div><b>Put the code on GitHub</b><p>New public repository, then Add file, Upload files: <code>main.py</code> and <code>requirements.txt</code>.</p></div></li>
          <li><div><b>Create a web service</b><p>On render.com, sign in with GitHub, then New, Web Service, and pick the repository.</p></div></li>
          <li><div><b>Fill in the settings</b>
            <pre>Language:       Python 3
Region:         {{ cfg.render_region or "Singapore" }}
Build command:  pip install -r requirements.txt
Start command:  gunicorn main:app
Instance type:  Free</pre></div></li>
          <li><div><b>Deploy</b><p>Click Deploy web service. Render installs the packages, starts the app and gives it an address. Every push to GitHub redeploys it.</p>
            <p>Live at {% if cfg.render_url %}<a href="{{ cfg.render_url }}">{{ cfg.render_url }}</a>{% else %}https://&lt;service-name&gt;.onrender.com{% endif %} with automatic https.</p></div></li>
        </ol>
      </div>
    </div>
  </section>

  <!-- ================= Live demo ================= -->
  <section id="demo" aria-labelledby="demo-h">
    <h2 id="demo-h">Live demo: this instance</h2>
    <p class="intro">These details are read live from the {{ info.platform }} instance that is serving this page.</p>
    <dl class="facts">
      {% for label, value in info.facts %}<div><dt>{{ label }}</dt><dd>{{ value }}</dd></div>{% endfor %}
    </dl>

    <div class="panel" style="margin-top:2rem">
      <h3>Run the CPU test here</h3>
      <p class="hint" style="margin-top:.4rem">Each request runs a CPU-heavy loop on the server and reports which instance answered.
        {% if info.key == "paas" %}Render's free plan runs a single instance, so every request is answered by the same container. Paid plans can add instances.
        {% else %}This EC2 instance has no auto scaling group, so every request is answered by the same machine.{% endif %}</p>
      <div class="actions">
        <button class="primary" data-n="1">Send 1 request</button>
        <button data-n="10">Send 10 at once</button>
        <button data-n="30">Send 30 at once</button>
      </div>
      <p class="summary" id="summary" aria-live="polite"></p>
      <ol class="tiles" id="tiles"></ol>
      <ul class="legend" id="legend"></ul>
    </div>
  </section>

  <!-- ================= Comparison ================= -->
  <section id="compare" aria-labelledby="cmp-h">
    <h2 id="cmp-h">Live comparison: AWS EC2 and Render</h2>
    <p class="intro">Your browser sends the same requests to both clouds, one cloud after the other, and measures how long each takes to answer.</p>

    <div class="panel" style="margin-top:1.5rem">
      <div class="form">
        <label>AWS EC2 address<input id="aws-url" type="url" placeholder="http://<public-ip>:8080" value="{{ cfg.aws_url }}"></label>
        <label>Render address<input id="paas-url" type="url" placeholder="https://<service-name>.onrender.com" value="{{ cfg.render_url }}"></label>
        <label>Requests per cloud
          <select id="req-n"><option selected>20</option><option>50</option><option>100</option></select></label>
        <label>Sent at the same time
          <select id="req-c"><option>1</option><option>3</option><option selected>6</option></select></label>
        <label>EC2 deployment time (seconds)<input id="dep-aws" type="number" min="0" inputmode="numeric" placeholder="from your stopwatch" value="{{ cfg.deploy_time_aws_s if cfg.deploy_time_aws_s is not none else '' }}"></label>
        <label>Render deployment time (seconds)<input id="dep-paas" type="number" min="0" inputmode="numeric" placeholder="from your stopwatch" value="{{ cfg.deploy_time_render_s if cfg.deploy_time_render_s is not none else '' }}"></label>
      </div>
      <p class="hint">Browsers send at most 6 requests at a time to a plain-http site, so the limit here is 6 for both clouds to keep the test fair.
        A free Render service sleeps after 15 minutes without traffic and takes about a minute to wake, so open the Render site once before you run the comparison.</p>
      <p class="notice" id="mixed" hidden></p>
      <div class="actions">
        <button class="primary" id="run-compare">Run comparison</button>
        <button id="download" disabled>Download results (CSV)</button>
      </div>
      <p class="progress" id="progress" aria-live="polite"></p>
    </div>

    <div class="charts">
      <div class="panel chart">
        <h3>Deployment time</h3>
        <p class="sub">Seconds from starting the deployment to a working URL. Lower is better.</p>
        <div id="chart-deploy"><p class="empty">Enter both stopwatch times above to draw this chart.</p></div>
      </div>
      <div class="panel chart">
        <h3>Response time on /load</h3>
        <p class="sub">Milliseconds, measured by your browser. Lower is better.</p>
        <div id="chart-latency"><p class="empty">Run the comparison to draw this chart.</p></div>
      </div>
    </div>

    <div class="panel scroll" style="margin-top:1.25rem">
      <h3>Results</h3>
      <table style="margin-top:.75rem">
        <thead><tr><th scope="col">Measure</th><th scope="col" class="th-aws">AWS EC2</th><th scope="col" class="th-paas">Render</th></tr></thead>
        <tbody id="results-body"><tr><td colspan="3" style="color:var(--ink-2)">No results yet. Run the comparison above.</td></tr></tbody>
      </table>
    </div>
  </section>

  <!-- ================= Resources ================= -->
  <section id="resources" aria-labelledby="res-h">
    <h2 id="res-h">Resource provisioning and management</h2>
    <div class="panel scroll" style="margin-top:1.5rem">
      <table>
        <thead><tr><th scope="col">Area</th><th scope="col" class="th-aws">AWS EC2</th><th scope="col" class="th-paas">Render</th></tr></thead>
        <tbody>
          <tr><th scope="row">Compute</th><td>I choose the instance type ({{ cfg.ec2_type }}) and the operating system image.</td><td>Instance type picked in the Render form: {{ cfg.render_plan }}.</td></tr>
          <tr><th scope="row">Network and firewall</th><td>I write the security group rules (ports 22 and 8080).</td><td>Render routes public traffic to the app. No firewall rules to write.</td></tr>
          <tr><th scope="row">HTTPS</th><td>None by default: the site is plain http on port 8080. Needs a domain, a certificate and a load balancer or Nginx.</td><td>Automatic https on the onrender.com address.</td></tr>
          <tr><th scope="row">Scaling</th><td>One instance. Scaling needs a launch template, an Auto Scaling group and a load balancer.</td><td>Free plan: one instance only. Paid plans can run more instances, scaled by hand or automatically on CPU and memory use.</td></tr>
          <tr><th scope="row">Monitoring</th><td>CloudWatch: CPU utilisation, network in and out, status checks (5-minute data points with basic monitoring).</td><td>Render dashboard: build and deploy logs, live application logs and a metrics page.</td></tr>
          <tr><th scope="row">Operating system</th><td>I install updates and patches myself.</td><td>Managed and patched by Render. No SSH access on the free plan.</td></tr>
          <tr><th scope="row">Cost when idle</th><td>Billed for every hour the instance is running, even with no traffic.</td><td>Free: 750 instance hours a month. The service sleeps after 15 minutes without traffic and takes about a minute to wake on the next request.</td></tr>
          <tr><th scope="row">Deploying an update</th><td>SSH in, replace the file, restart gunicorn. Brief downtime.</td><td>Push the change to GitHub. Render rebuilds and redeploys automatically.</td></tr>
        </tbody>
      </table>
    </div>
  </section>

  <!-- ================= Analysis ================= -->
  <section id="analysis" aria-labelledby="an-h">
    <h2 id="an-h">Critical comparison</h2>
    <div class="points">
      <div><h3>Control or convenience</h3>
        <p>EC2 gives full control of the operating system, installed software, background processes and disk. That control comes with work: patching, firewall rules and running the web server myself. Render removes that work, but on the free plan there is no SSH access and nothing to change below the application.</p></div>
      <div><h3>Scaling</h3>
        <p>Render's free plan runs one instance; on a paid plan, more instances are a setting in the dashboard. On EC2 the same result needs several separate services wired together (launch template, Auto Scaling group, load balancer, CloudWatch alarms), but each can be tuned in detail.</p></div>
      <div><h3>Speed of delivery</h3>
        <p>Render went from a GitHub repository to a public https address by filling in one form. EC2 needed a machine, a firewall, an SSH session and manual setup before the first request could be served.</p></div>
      <div><h3>Performance</h3>
        <p>The live comparison above measures response time from the same browser to both clouds. Two things shape the numbers: CPU size (Render's free plan has 0.1 CPU, so the CPU task runs slower) and distance, since a region far from the viewer adds network time to every request{% if cfg.aws_region and cfg.render_region %} (EC2 here runs in {{ cfg.aws_region }}, Render in {{ cfg.render_region }}){% endif %}. A sleeping free Render service also makes the first request much slower: that is its cold start.</p></div>
    </div>

    <h3 style="margin-top:2.5rem">Conclusion</h3>
    <div class="verdict">
      <div class="panel aws"><h3 class="th-aws">Choose AWS EC2 when</h3>
        <ul><li>the app needs custom OS packages or background services</li><li>it must keep files on local disk</li><li>you need detailed control of the network and the machine</li></ul></div>
      <div class="panel paas"><h3 class="th-paas">Choose a PaaS like Render when</h3>
        <ul><li>speed of deployment matters most</li><li>you want https and deploys from Git without managing a server</li><li>the app is a stateless web service</li></ul></div>
    </div>
  </section>

  <footer>2302IT702 Cloud Computing, Activity II: inter-cloud web application deployment{% if cfg.student %}. {{ cfg.student }}{% endif %}.
    Served by {{ info.platform }}. <a href="/health">Instance details (JSON)</a></footer>
</main>

<script>
(() => {
  const SERVE_TAG = {{ serve_tag | tojson }};
  const PLATFORM = {{ info.key | tojson }};
  const started = new Date({{ started | tojson }});
  const RE = /Completed in ([\d.]+) seconds on (\S+)/;
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // Long instance IDs: shorten the big one, full ID stays in the tooltip and the live demo
  const heroId = $("hero-id");
  if (heroId.textContent.length > 22) heroId.textContent = heroId.textContent.slice(0, 8) + "…" + heroId.textContent.slice(-6);

  // This site's own address fills its own field
  if (PLATFORM === "aws" && location.hostname !== "localhost" && !$("aws-url").value) $("aws-url").value = location.origin;
  if (PLATFORM === "paas" && !$("paas-url").value) $("paas-url").value = location.origin;

  const uptime = $("uptime");
  const tick = () => {
    const s = Math.max(0, Math.round((Date.now() - started) / 1000));
    const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
    uptime.textContent = "for " + (h ? h + " h " : "") + (h || m ? m + " min " : "") + (s % 60) + " s";
  };
  tick(); setInterval(tick, 1000);

  async function hit(base, i, timeoutMs = 60000) {
    const url = base.replace(/\/+$/, "") + "/load?r=" + Date.now() + "-" + i;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    const t0 = performance.now();
    try {
      const r = await fetch(url, { cache: "no-store", signal: ctrl.signal });
      const text = await r.text();
      const ms = performance.now() - t0;
      const m = text.match(RE);
      if (!r.ok || !m) throw new Error("HTTP " + r.status);
      return { ok: true, ms, start: t0, compute: parseFloat(m[1]) * 1000, instance: m[2] };
    } catch (e) {
      return { ok: false, ms: performance.now() - t0, start: t0, error: e.name === "AbortError" ? "timed out" : (e.message || "network error") };
    } finally { clearTimeout(timer); }
  }

  // ---------------- live demo on this instance ----------------
  const colours = ["--i0", "--i1", "--i2", "--i3", "--i4"];
  let letters = new Map();
  const letterFor = (id) => { if (!letters.has(id)) letters.set(id, letters.size); return letters.get(id); };
  const tagEl = (idx) => {
    const t = document.createElement("span");
    t.className = "tag"; t.textContent = String.fromCharCode(65 + idx);
    t.style.background = `var(${colours[idx % colours.length]})`;
    return t;
  };
  const demoButtons = [...document.querySelectorAll("button[data-n]")];

  async function runDemo(n) {
    demoButtons.forEach(b => b.disabled = true);
    const tiles = $("tiles"), legend = $("legend"), summary = $("summary");
    tiles.innerHTML = ""; legend.innerHTML = ""; letters = new Map();
    summary.textContent = `Sending ${n} request${n > 1 ? "s" : ""}…`;
    const results = await Promise.all(Array.from({ length: n }, (_, i) => hit("", i).then(r => {
      const li = document.createElement("li");
      li.className = "tile" + (r.ok ? "" : " fail");
      if (r.ok) {
        li.append(tagEl(letterFor(r.instance)));
        const ms = document.createElement("span"); ms.className = "ms"; ms.textContent = Math.round(r.ms) + " ms";
        li.append(ms); li.title = r.instance;
      } else li.textContent = "Failed (" + r.error + ")";
      tiles.append(li);
      return r;
    })));
    const ok = results.filter(r => r.ok).map(r => r.ms);
    if (ok.length) {
      const avg = Math.round(ok.reduce((a, b) => a + b, 0) / ok.length), k = letters.size;
      summary.innerHTML = `<b>${ok.length}</b> of ${n} succeeded, average <b>${avg} ms</b>, fastest ${Math.round(Math.min(...ok))} ms, slowest ${Math.round(Math.max(...ok))} ms, answered by <b>${k} instance${k > 1 ? "s" : ""}</b>.`
        + (results.length - ok.length ? ` ${results.length - ok.length} failed.` : "");
    } else summary.textContent = `All ${n} requests failed. Check that the app is running, then try again.`;
    for (const [id, idx] of letters) {
      const li = document.createElement("li");
      li.append(tagEl(idx));
      const code = document.createElement("code"); code.textContent = id; li.append(code);
      if (id === SERVE_TAG) li.append(document.createTextNode(" (served this page)"));
      legend.append(li);
    }
    demoButtons.forEach(b => b.disabled = false);
  }
  demoButtons.forEach(b => b.addEventListener("click", () => runDemo(+b.dataset.n)));

  // ---------------- live comparison ----------------
  const CLOUDS = [
    { key: "aws", name: "AWS EC2", input: "aws-url", color: "#257de0" },
    { key: "paas", name: "Render", input: "paas-url", color: "#f47230" },
  ];
  let lastRows = null;

  function checkMixed() {
    const box = $("mixed");
    const blocked = location.protocol === "https:" && CLOUDS.some(c => $(c.input).value.trim().startsWith("http:"));
    if (blocked) {
      const aws = $("aws-url").value.trim().replace(/\/+$/, "");
      box.innerHTML = `This page is open over https, and browsers block requests from an https page to a plain-http address like the EC2 site. Open the comparison from the EC2 copy of this site instead: <a href="${esc(aws)}/#compare">${esc(aws)}/#compare</a>`;
      box.hidden = false;
    } else box.hidden = true;
    return blocked;
  }
  CLOUDS.forEach(c => $(c.input).addEventListener("input", checkMixed));
  checkMixed();

  async function runCloud(cloud, base, n, conc, done) {
    // First request may wake a sleeping service: allow 2 minutes and one retry
    let first = await hit(base, "first", 120000);
    if (!first.ok) first = await hit(base, "first-retry", 120000);
    const results = []; let next = 0;
    const t0 = performance.now();
    async function worker() {
      while (next < n) { const i = next++; results.push(await hit(base, i)); done(); }
    }
    await Promise.all(Array.from({ length: Math.min(conc, n) }, worker));
    const wall = (performance.now() - t0) / 1000;
    return { cloud, first, results, wall };
  }

  function stats(run) {
    const ok = run.results.filter(r => r.ok);
    const lat = ok.map(r => r.ms).sort((a, b) => a - b);
    const q = (p) => { if (!lat.length) return NaN; const i = (lat.length - 1) * p, lo = Math.floor(i), hi = Math.ceil(i); return lat[lo] + (lat[hi] - lat[lo]) * (i - lo); };
    const mean = lat.length ? lat.reduce((a, b) => a + b, 0) / lat.length : NaN;
    const comp = ok.map(r => r.compute);
    return {
      requests: run.results.length, ok: ok.length, failed: run.results.length - ok.length,
      first: run.first.ok ? run.first.ms : NaN, mean, median: q(.5), p95: q(.95),
      min: lat.length ? lat[0] : NaN, max: lat.length ? lat[lat.length - 1] : NaN,
      throughput: run.wall > 0 ? ok.length / run.wall : NaN,
      compute: comp.length ? comp.reduce((a, b) => a + b, 0) / comp.length : NaN,
      instances: new Set(ok.map(r => r.instance)).size,
      firstError: (run.results.find(r => !r.ok) || (run.first.ok ? {} : run.first)).error,
    };
  }

  const fmt = (v, d = 0) => Number.isFinite(v) ? v.toFixed(d) : "–";

  function niceMax(v) {
    if (!(v > 0)) return 1;
    const raw = v / 4, mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 2.5, 5, 10].map(s => s * mag).find(s => s >= raw);
    return { step, max: Math.ceil(v * 1.12 / step) * step };
  }

  function barChart(el, groups, series, unit) {
    const W = 560, H = 290, L = 52, R = 8, T = 26, B = 38;
    const all = series.flatMap(s => s.values).filter(Number.isFinite);
    if (!all.length) { el.innerHTML = '<p class="empty">No data to draw.</p>'; return; }
    const { step, max } = niceMax(Math.max(...all));
    const y = v => T + (H - T - B) * (1 - v / max);
    const gw = (W - L - R) / groups.length, bw = Math.min(46, (gw * 0.72) / series.length);
    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(groups.join(", "))} for ${esc(series.map(s => s.name).join(" and "))}">`;
    for (let v = 0; v <= max + 1e-9; v += step) {
      svg += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="${v === 0 ? "#b7c4d2" : "#e3e9f0"}" />`;
      svg += `<text x="${L - 8}" y="${y(v) + 4}" text-anchor="end" font-size="13" fill="#536376">${+v.toFixed(2)}</text>`;
    }
    groups.forEach((g, gi) => {
      const cx = L + gw * gi + gw / 2;
      svg += `<text x="${cx}" y="${H - 12}" text-anchor="middle" font-size="14" fill="#13202f">${esc(g)}</text>`;
      series.forEach((s, si) => {
        const v = s.values[gi]; if (!Number.isFinite(v)) return;
        const x = cx + (si - series.length / 2) * (bw + 2) + 1, yy = y(v), h = Math.max(0, y(0) - yy);
        const r = Math.min(4, h, bw / 2);
        svg += `<path d="M${x},${y(0)} V${yy + r} Q${x},${yy} ${x + r},${yy} H${x + bw - r} Q${x + bw},${yy} ${x + bw},${yy + r} V${y(0)} Z" fill="${s.color}"><title>${esc(s.name)}, ${esc(g)}: ${fmt(v)} ${unit}</title></path>`;
        svg += `<text x="${x + bw / 2}" y="${yy - 6}" text-anchor="middle" font-size="14" font-weight="500" fill="#13202f">${fmt(v)}</text>`;
      });
    });
    svg += `</svg>`;
    const key = `<div class="serieskey">${series.map(s => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join("")}</div>`;
    el.innerHTML = key + svg;
  }

  function drawDeploy() {
    const a = parseFloat($("dep-aws").value), g = parseFloat($("dep-paas").value);
    if (!(Number.isFinite(a) && Number.isFinite(g))) {
      $("chart-deploy").innerHTML = '<p class="empty">Enter both stopwatch times above to draw this chart.</p>'; return;
    }
    barChart($("chart-deploy"), ["Deployment time"], [
      { name: "AWS EC2", color: CLOUDS[0].color, values: [a] },
      { name: "Render", color: CLOUDS[1].color, values: [g] }], "s");
  }
  ["dep-aws", "dep-paas"].forEach(id => $(id).addEventListener("input", drawDeploy));
  drawDeploy();

  $("run-compare").addEventListener("click", async () => {
    const bases = CLOUDS.map(c => $(c.input).value.trim());
    const prog = $("progress");
    if (bases.some(b => !/^https?:\/\//.test(b))) { prog.textContent = "Enter both addresses, starting with http:// or https://, then run the comparison."; return; }
    if (checkMixed()) { prog.textContent = "Blocked by the browser: see the note above."; return; }
    const n = +$("req-n").value, conc = +$("req-c").value;
    const btn = $("run-compare"); btn.disabled = true; $("download").disabled = true;
    const runs = [];
    for (let i = 0; i < CLOUDS.length; i++) {
      let count = 0;
      prog.textContent = `Testing ${CLOUDS[i].name}: 0 of ${n}`;
      runs.push(await runCloud(CLOUDS[i], bases[i], n, conc, () => { prog.textContent = `Testing ${CLOUDS[i].name}: ${++count} of ${n}`; }));
    }
    const S = runs.map(stats);
    const when = new Date().toLocaleString();
    const failedAll = S.map((s, i) => s.ok === 0 ? `${CLOUDS[i].name} (${s.firstError || "no response"})` : null).filter(Boolean);
    prog.textContent = failedAll.length
      ? `No successful responses from ${failedAll.join(" and ")}. Check the address and that the app is running.`
      : `Finished ${when}: ${n} requests per cloud, ${conc} at a time, from this browser.`;

    barChart($("chart-latency"), ["Mean", "Median", "95th percentile"], CLOUDS.map((c, i) => ({
      name: c.name, color: c.color, values: [S[i].mean, S[i].median, S[i].p95] })), "ms");

    const rows = [
      ["Successful requests", s => `${s.ok} of ${s.requests}`],
      ["First request", s => fmt(s.first) + " ms"],
      ["Mean response time", s => fmt(s.mean) + " ms"],
      ["Median response time", s => fmt(s.median) + " ms"],
      ["95th percentile", s => fmt(s.p95) + " ms"],
      ["Fastest / slowest", s => `${fmt(s.min)} / ${fmt(s.max)} ms`],
      ["Throughput", s => fmt(s.throughput, 1) + " requests/s"],
      ["Server CPU time per request", s => fmt(s.compute) + " ms"],
      ["Instances that answered", s => String(s.instances)],
      ["Deployment time (stopwatch)", (s, i) => { const v = parseFloat($(i ? "dep-paas" : "dep-aws").value); return Number.isFinite(v) ? v + " s" : "–"; }],
    ];
    $("results-body").innerHTML = rows.map(([label, f]) =>
      `<tr><th scope="row">${label}</th><td class="num">${esc(f(S[0], 0))}</td><td class="num">${esc(f(S[1], 1))}</td></tr>`).join("");

    lastRows = [["measure", "aws_ec2", "render"], ...rows.map(([label, f]) => [label, f(S[0], 0), f(S[1], 1)]),
      ["Requests per cloud", n, n], ["Concurrency", conc, conc], ["Measured at", when, when]];
    btn.disabled = false; $("download").disabled = false;
  });

  $("download").addEventListener("click", () => {
    if (!lastRows) return;
    const csv = lastRows.map(r => r.map(v => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "cloud-comparison-results.csv"; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
})();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
