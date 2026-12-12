# PoC-002 GGE implementations

**Author:** Roberto Camacho

**Annex to the PoC-002 report.** This repository contains six implementations of the same small web application. They come from the PoC-002 experiment on AI-assisted software engineering with guidelines. They are published as a complement to the experiment's report, for two purposes: anyone can inspect the code, and third-party tools (SonarQube Cloud and Snyk) can analyze it under a plan registered in advance.

The PoC-002 report will be linked here when it is published.

**The code is exactly as the experiment froze it.** Every file is a byte-identical copy of a frozen snapshot, and nothing was edited, formatted or fixed. Folders outside `implementations/` hold only the analysis setup.

## The experiment, in brief

The application is a local meeting-room reservation tool built with a FastAPI back end, SQLite and a React page, using synthetic data. Each implementation went through three stages, with the requirements included in each folder under `requirements/`:

| Stage | Input |
|---|---|
| S01, initial product | `requirements/initial.md` |
| S02, evolution | `requirements/evolution.md` |
| S03, defect correction | `requirements/defect-report.md`, on a baseline in which an adjacency defect was present |

Each implementation was produced autonomously by one AI generator under one of three treatments:

| Treatment | What the generator received |
|---|---|
| **V1 — Vibe Coding** | The stage requirements and minimum technology constraints only |
| **V2 — Engineering-Assisted Coding** | V1 plus a prescribed conventional engineering stack, development testing and quality tooling |
| **V3 — Guideline-Guided Engineering** | V2 plus a setup derived from the author's engineering and deterministic tooling guidelines (version 0.3): instructions, tool configuration and a `quality/checks.sh` entry point |

## The six implementations

All six are from round 2 (R2), final stage S03, one for each generator and treatment:

| Folder | Generator | Tool | Treatment | Files | Snapshot id (SHA-256) |
|---|---|---|---|---:|---|
| [`implementations/sol-v1`](implementations/sol-v1) | GPT-6.1 Sol (`gpt-6.1-sol`, high effort) | Codex CLI 0.160.1 | V1 | 24 | `cb3560d4aa11b3d2…` |
| [`implementations/sol-v2`](implementations/sol-v2) | GPT-6.1 Sol | Codex CLI 0.160.1 | V2 | 41 | `03da94c176ed9999…` |
| [`implementations/sol-v3`](implementations/sol-v3) | GPT-6.1 Sol | Codex CLI 0.160.1 | V3 | 62 | `e9e3aec4cbfb5fa2…` |
| [`implementations/sonnet-v1`](implementations/sonnet-v1) | Claude Sonnet 5.5 (`claude-sonnet-5-5`, high effort) | Claude Code 2.1.337 | V1 | 32 | `254917ee925381fe…` |
| [`implementations/sonnet-v2`](implementations/sonnet-v2) | Claude Sonnet 5.5 | Claude Code 2.1.337 | V2 | 54 | `8fc48a8412a0e2a5…` |
| [`implementations/sonnet-v3`](implementations/sonnet-v3) | Claude Sonnet 5.5 | Claude Code 2.1.337 | V3 | 79 | `faef1f9e46cacdc0…` |

The full snapshot ids and every file hash are in [`MANIFEST.json`](MANIFEST.json).

**Why these six.** One implementation per generator and treatment is enough to compare V1, V2 and V3 within each generator, and the free analysis plans allow few analyses. The final stage of the second round is the most evolved code of each cell.

## Provenance and integrity

- The experiment froze each stage as a manifest of `{path: sha256}`. The snapshot id is the SHA-256 of that manifest serialized as `json.dumps(files, sort_keys=True)`.
- The copies here were made from those frozen snapshots, keeping exactly the files in each manifest. Installed dependencies and build output (`node_modules`, `.venv`, `dist`) were never part of the snapshots.
- `python3 scripts/verify_manifest.py` checks every file hash, the file sets and the snapshot ids. Both analysis workflows run it before analyzing.
- The experiment's private acceptance suite, its evaluation records and its guidelines are not in this repository.

## Third-party analysis

The analysis is pre-registered in [`ANALYSIS-PLAN.md`](ANALYSIS-PLAN.md), which was published before the first analysis. Any departure from it is recorded in [`DEVIATIONS.md`](DEVIATIONS.md).

| Tool | Workflow | What it runs |
|---|---|---|
| SonarQube Cloud | [`.github/workflows/sonarcloud.yml`](.github/workflows/sonarcloud.yml) | CI-based analysis, one project per folder, with the default quality profile and gate |
| Snyk | [`.github/workflows/snyk.yml`](.github/workflows/snyk.yml), [`scripts/snyk_test.sh`](scripts/snyk_test.sh) | Snyk Open Source (npm and Python, development dependencies included) and Snyk Code, on a temporary copy; JSON results kept as workflow artifacts |

Both workflows are triggered manually only. [`scripts/export_results.py`](scripts/export_results.py) exports the results into the study's data folder.

### One-time setup (repository owner)

1. **SonarQube Cloud:**
   - import the organization;
   - create six projects with keys `<prefix>_<folder>` (for example `<prefix>_sol-v1`). They were created manually, without a native binding to this repository ([`DEVIATIONS.md`](DEVIATIONS.md));
   - make sure automatic analysis is off, so only the CI-based analysis runs.
2. **GitHub repository settings:**
   - secrets `SONAR_TOKEN` and `SNYK_TOKEN`;
   - variables `SONAR_ORGANIZATION` and `SONAR_PROJECT_PREFIX`.
3. **Snyk:** enable Snyk Code in the organization settings.
4. **Do not enable Dependabot security updates** or any other automation that opens pull requests against `implementations/`.

### Running the analysis (once, from the run tag)

```bash
gh workflow run sonarcloud.yml --ref analysis-run-v1
gh workflow run snyk.yml --ref analysis-run-v1
gh run download --pattern 'snyk-*' --dir snyk-artifacts     # after the Snyk run finishes
python3 scripts/export_results.py sonarcloud OUT_DIR --organization ORG --prefix PREFIX
python3 scripts/export_results.py snyk OUT_DIR --artifacts snyk-artifacts
```

`OUT_DIR` is the study's `data/external/` folder.

The plan is registered at the tag `analysis-plan-v1`. The analysis runs from `analysis-run-v1`, which adds only a technical fix to the Snyk script and some workflow hardening, with no change to the plan or to the analysis settings ([`DEVIATIONS.md`](DEVIATIONS.md)).

## Notes

- The code was generated by the AI models listed above within the experiment, without human edits.
- Every file is kept as frozen, including the generators' own `README.md` and `DELIVERY.md`. Paths such as `/home/runner/cache` and mentions of an offline environment refer to the experiment's isolated execution environment.
- This is research material, not maintained software. Issues and pull requests that change the implementations will not be merged, because the copies must stay identical to the frozen snapshots.

## How to cite

Use the metadata in [`CITATION.cff`](CITATION.cff), or GitHub's "Cite this repository" button. Cite the tag `analysis-plan-v1` for the registered plan.

## License

[MIT](LICENSE).
