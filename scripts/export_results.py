"""Export the third-party analysis results into a study data folder (Python 3.11+, standard library only).

  python3 scripts/export_results.py sonarcloud OUT_DIR --organization ORG --prefix PREFIX
  python3 scripts/export_results.py snyk OUT_DIR --artifacts DIR

sonarcloud: reads the public SonarQube Cloud Web API for the six projects PREFIX_<id> (no token needed for public
  projects; SONAR_TOKEN is used if set) and writes OUT_DIR/sonarcloud/<id>.json with the measures, the quality gate,
  the analyses, every issue and every security hotspot, plus a summary.
snyk: reads the JSON files downloaded from the Snyk workflow artifacts (DIR/snyk-<id>/...) and writes
  OUT_DIR/snyk/<id>.json with unique vulnerabilities by severity, split into runtime and development dependencies,
  and Snyk Code results by level.
Both write OUT_DIR/summary-<tool>.csv (one row per implementation) and OUT_DIR/export-manifest.json (retrieval
time, plan reference and SHA-256 of every file written). Values are copied as the tools report them; nothing is scored.
"""
import argparse, csv, hashlib, json, os, re, sys, tomllib, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = json.loads((ROOT / "MANIFEST.json").read_text())
IDS = [i["id"] for i in MANIFEST["implementations"]]
API = "https://sonarcloud.io/api/"
# Pre-registered metric keys (ANALYSIS-PLAN.md section 5). Keys the service does not return are recorded as missing.
METRICS = ["ncloc", "files", "functions", "complexity", "cognitive_complexity", "comment_lines_density",
           "duplicated_lines_density", "duplicated_blocks", "bugs", "vulnerabilities", "code_smells", "security_hotspots",
           "sqale_index", "sqale_debt_ratio", "sqale_rating", "reliability_rating", "security_rating",
           "security_review_rating", "software_quality_maintainability_issues", "software_quality_reliability_issues",
           "software_quality_security_issues", "software_quality_maintainability_rating",
           "software_quality_reliability_rating", "software_quality_security_rating"]


def get(path, **params):
    req = urllib.request.Request(API + path + "?" + urllib.parse.urlencode(params))
    if os.environ.get("SONAR_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["SONAR_TOKEN"])
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def paged(path, key, **params):
    items, page = [], 1
    while True:
        data = get(path, ps=500, p=page, **params)
        items += data.get(key, [])
        total = data.get("paging", {}).get("total", data.get("total", len(items)))
        if len(items) >= total or not data.get(key):
            return items
        page += 1


def sonarcloud(out, org, prefix):
    rows = []
    # Ask only for metric keys the service defines: one unknown key makes the whole measures request fail (404).
    known = {m["key"] for m in paged("metrics/search", "metrics")}
    asked = [m for m in METRICS if m in known]
    for i in IDS:
        key = f"{prefix}_{i}"
        # The analysis runs from a tag, so it may land on the main branch or on a branch named after the ref:
        # use the main branch if it has an analysis, otherwise the most recently analyzed branch.
        branches = get("project_branches/list", project=key).get("branches", [])
        analyzed = [b for b in branches if b.get("analysisDate")]
        main_b = [b for b in analyzed if b.get("isMain")]
        branch = (main_b or sorted(analyzed, key=lambda b: b["analysisDate"], reverse=True) or [{}])[0].get("name")
        on = {"branch": branch} if branch else {}
        measures = {m["metric"]: m.get("value") for m in
                    get("measures/component", component=key, metricKeys=",".join(asked), **on)["component"]["measures"]}
        issues = paged("issues/search", "issues", componentKeys=key, organization=org, **on)
        hotspots = paged("hotspots/search", "hotspots", projectKey=key, **on)
        data = {
            "id": i, "project_key": key, "organization": org, "branch": branch,
            "branches": [{k: b.get(k) for k in ("name", "isMain", "analysisDate")} for b in branches],
            "analyses": get("project_analyses/search", project=key, organization=org, **on).get("analyses", []),
            "quality_gate": get("qualitygates/project_status", projectKey=key, **on).get("projectStatus", {}),
            "measures": {m: measures.get(m) for m in METRICS},
            "missing_metrics": [m for m in METRICS if m not in measures],
            "undefined_metrics": [m for m in METRICS if m not in known],
            "issues": issues, "hotspots": hotspots,
            "summary": {
                "issues_by_type": count(issues, "type"), "issues_by_severity": count(issues, "severity"),
                "issues_by_rule": count(issues, "rule"),
                "hotspots_by_probability": count(hotspots, "vulnerabilityProbability"),
            },
        }
        write(out / "sonarcloud" / f"{i}.json", data)
        rows.append({"tool": "sonarcloud", "id": i, **{m: measures.get(m, "") for m in METRICS},
                     "analysis_date": (data["analyses"] or [{}])[0].get("date", ""),
                     "quality_gate": data["quality_gate"].get("status", "")})
        print(f"sonarcloud {i}: {len(issues)} issues, {len(hotspots)} hotspots")
    return rows


def count(items, field):
    c = {}
    for x in items:
        c[x.get(field)] = c.get(x.get(field), 0) + 1
    return dict(sorted(c.items(), key=lambda kv: str(kv[0])))


def runtime_names(impl):
    """Top-level runtime dependency names (npm: dependencies; Python: [project].dependencies or requirements.txt)."""
    base = ROOT / "implementations" / impl
    pkg = next((p for p in (base / "package.json", base / "frontend/package.json") if p.exists()), None)
    npm = set(json.loads(pkg.read_text()).get("dependencies", {})) if pkg else set()
    norm = lambda s: re.split(r"[\s<>=!~\[;]", s.strip(), maxsplit=1)[0].lower().replace("_", "-")
    if (base / "pyproject.toml").exists():
        py = {norm(d) for d in tomllib.loads((base / "pyproject.toml").read_text()).get("project", {}).get("dependencies", [])}
    else:
        py = {norm(l) for l in (base / "requirements.txt").read_text().splitlines() if l.strip() and not l.startswith(("#", "-"))}
    return npm, py


def oss(path, runtime):
    if not path.exists():
        return {"status": "missing"}
    data = json.loads(path.read_text())
    unique = {}
    for v in data.get("vulnerabilities", []):
        top = (v.get("from") or [None, None])[1:2]
        top = re.sub(r"@[^@]*$", "", top[0]).lower().replace("_", "-") if top and top[0] else ""
        k = (v.get("id"), v.get("packageName"), v.get("version"))
        unique.setdefault(k, {"id": k[0], "package": k[1], "version": k[2], "severity": v.get("severity"),
                              "title": v.get("title"), "dependency": "runtime" if top in runtime else "development",
                              "top_level": set()})["top_level"].add(top)
    vulns = [{**u, "top_level": sorted(u["top_level"])} for u in unique.values()]
    return {"status": "ok", "ok": data.get("ok"), "dependency_count": data.get("dependencyCount"),
            "package_manager": data.get("packageManager"), "vulnerabilities": vulns,
            "by_severity": count(vulns, "severity"),
            "by_dependency": count(vulns, "dependency"),
            "vulnerable_packages": len({(u["package"], u["version"]) for u in vulns})}


def code(path, exit_code=None):
    if not path.exists():
        # Snyk Code writes no JSON file when it finds nothing (exit 0): that is zero results, not missing data.
        if exit_code == "0":
            return {"status": "ok", "results": [], "by_level": {}, "note": "no output file; exit 0 (no issues)"}
        return {"status": "missing"}
    data = json.loads(path.read_text())
    results = [r for run in data.get("runs", []) for r in run.get("results", [])]
    return {"status": "ok", "results": [{"rule": r.get("ruleId"), "level": r.get("level"),
                                         "message": r.get("message", {}).get("text"),
                                         "locations": [l.get("physicalLocation", {}).get("artifactLocation", {}).get("uri")
                                                       for l in r.get("locations", [])]} for r in results],
            "by_level": count([{"level": r.get("level")} for r in results], "level")}


def snyk(out, artifacts):
    rows = []
    for i in IDS:
        d = artifacts / f"snyk-{i}"
        npm_rt, py_rt = runtime_names(i)
        status = (d / f"snyk-{i}-status.txt").read_text() if (d / f"snyk-{i}-status.txt").exists() else ""
        codes = dict(re.findall(r"^(\w+) exit=(\S+)$", status, re.M))
        data = {"id": i, "exit_codes": status.split(),
                "open_source_npm": oss(d / f"snyk-oss-{i}-npm.json", npm_rt),
                "open_source_python": oss(d / f"snyk-oss-{i}-python.json", py_rt),
                "code": code(d / f"snyk-code-{i}.json", codes.get("code"))}
        write(out / "snyk" / f"{i}.json", data)
        row = {"tool": "snyk", "id": i}
        for part in ("open_source_npm", "open_source_python"):
            for sev in ("critical", "high", "medium", "low"):
                row[f"{part}_{sev}"] = data[part].get("by_severity", {}).get(sev, 0) if data[part]["status"] == "ok" else ""
            row[f"{part}_development"] = data[part].get("by_dependency", {}).get("development", "")
        for lvl in ("error", "warning", "note"):
            row[f"code_{lvl}"] = data["code"].get("by_level", {}).get(lvl, 0) if data["code"]["status"] == "ok" else ""
        rows.append(row)
        print(f"snyk {i}: npm {data['open_source_npm'].get('by_severity')}, python "
              f"{data['open_source_python'].get('by_severity')}, code {data['code'].get('by_level')}")
    return rows


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=sorted) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tool", choices=["sonarcloud", "snyk"])
    ap.add_argument("out", type=Path)
    ap.add_argument("--organization")
    ap.add_argument("--prefix")
    ap.add_argument("--artifacts", type=Path)
    ap.add_argument("--plan-ref", default="analysis-plan-v1 (run from analysis-run-v1)", help="plan tag and the tag the analysis ran from")
    a = ap.parse_args()
    if a.tool == "sonarcloud":
        if not (a.organization and a.prefix):
            sys.exit("sonarcloud needs --organization and --prefix")
        rows = sonarcloud(a.out, a.organization, a.prefix)
    else:
        if not a.artifacts:
            sys.exit("snyk needs --artifacts")
        rows = snyk(a.out, a.artifacts)
    with (a.out / f"summary-{a.tool}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    mpath = a.out / "export-manifest.json"
    man = json.loads(mpath.read_text()) if mpath.exists() else {}
    man[a.tool] = {"retrieved_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "plan_ref": a.plan_ref,
                   "snapshots": {i["id"]: i["snapshot_id"] for i in MANIFEST["implementations"]},
                   "files": {str(p.relative_to(a.out)): hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in sorted((a.out / a.tool).glob("*.json")) + [a.out / f"summary-{a.tool}.csv"]}}
    mpath.write_text(json.dumps(man, indent=1) + "\n")


if __name__ == "__main__":
    main()
