# Pre-registered analysis plan

**Author:** Roberto Camacho
**Plan version:** 1. It is fixed by the git tag `analysis-plan-v1`, which is published before any analysis runs. The tag's public commit date is the registration date.
**Changes after registration:** recorded in [`DEVIATIONS.md`](DEVIATIONS.md), with date and reason. This plan is never edited in place.

## 1. Purpose

Obtain an independent, third-party view of the six PoC-002 implementations using two widely used tools. The study's own evaluation was done by an AI reviewer (R01) and a single human evaluator (R02) who is also the guidelines author. This plan adds external evidence that is:
- reproducible: fixed settings, fixed code, public results;
- not tuned after seeing the results.

The analysis is descriptive. It can corroborate or contradict the study's findings. It cannot change the study's locked evaluations, verdicts or guideline classification.

## 2. Material

The six folders under `implementations/`: round 2, stage S03, generators GPT-6.1 Sol and Claude Sonnet 5.5, treatments V1, V2 and V3.
- Their files and snapshot ids are fixed in [`MANIFEST.json`](MANIFEST.json); `scripts/verify_manifest.py` checks them before every analysis.
- The implementations are never modified, before or after the analysis.

## 3. Tools

| Tool | Products | Plan |
|---|---|---|
| SonarQube Cloud | Code analysis: reliability, security, maintainability, duplication, complexity, security hotspots | Free plan, public projects |
| Snyk | Snyk Open Source (dependency vulnerabilities) and Snyk Code (static analysis) | Free plan |

Analyzer versions, rule sets and dates are whatever each service runs on the analysis date. They are recorded from the services' own output when the results are exported.

## 4. Fixed configuration

**SonarQube Cloud** (settings in [`.github/workflows/sonarcloud.yml`](.github/workflows/sonarcloud.yml)):
- one project per folder, CI-based analysis, automatic analysis off;
- the organization's default quality profiles ("Sonar way") and default quality gate;
- the same settings for all six projects:
  - lockfiles, `fixtures/` and `requirements/` excluded;
  - test files classified as tests by the same path patterns everywhere;
  - Python version 3.12;
- tests are not executed, so coverage is not imported. The study measured coverage separately.

**Snyk** (settings in [`.github/workflows/snyk.yml`](.github/workflows/snyk.yml) and [`scripts/snyk_test.sh`](scripts/snyk_test.sh)):
- **Open Source, npm:** the single `package-lock.json` of each implementation, with development dependencies included (`--dev`).
- **Open Source, Python:** the locked dependency set.
  - uv projects (V2, V3): all dependency groups exported from `uv.lock` and installed in a fresh virtual environment.
  - pip projects (V1): their requirements files.
- **Snyk Code:** default settings, over the whole implementation.
- Every test runs on a temporary copy.

No rule is disabled, no finding is suppressed and no threshold is changed, for any project.

## 5. Measures

All measures are recorded as the tools report them.

**SonarQube Cloud:**
- **Primary:** maintainability issues (code smells) per 1,000 lines of code (`code_smells` / `ncloc` × 1,000).
- **Secondary:**
  - bugs and vulnerabilities;
  - security hotspots;
  - technical debt ratio (`sqale_debt_ratio`) and the three ratings;
  - duplicated lines density;
  - cognitive complexity per function (`cognitive_complexity` / `functions`);
  - the quality gate status;
  - where the service reports them, the "software quality" issue counts and ratings.
- **Context:** `ncloc`, `files`, `functions`.

**Snyk:**
- **Primary:** unique vulnerable npm packages from development dependencies.
- **Secondary:**
  - unique vulnerabilities by severity, for npm and Python, split into runtime and development dependencies;
  - Snyk Code results by level.

**How dependencies are classified.**
- A vulnerability counts as **runtime** when its top-level dependency is declared as a runtime dependency (npm `dependencies`; Python `[project].dependencies`, or `requirements.txt` in V1). Otherwise it counts as **development**.
- `sol-v1` declares its test tools in its only requirements file, so they count as runtime there.

## 6. Expectations stated before the analysis

| # | Expectation | Basis in the study |
|---|---|---|
| E1 | **Snyk, npm:** each V3 has more vulnerable development packages than the V1 and V2 of the same generator. The difference comes through `remark-cli` and `remark-validate-links` | The V3 setup added those packages for a documentation-link check. The study's post-freeze audit (December 2026) found 0 vulnerable packages in V1 and V2 and 9 moderate ones in each V3 |
| E2 | **SonarQube Cloud:** maintainability issues per 1,000 lines are lower or equal in V3 than in V2, in each generator | Both study evaluations rated V3 at least as high as V2 in every design and maintainability dimension, and V3 had fewer lint findings in the study's own measurements |

**No directional expectation** for the rest. It is reported descriptively:
- bugs, vulnerabilities, hotspots and Snyk Code results: few or none are expected in all six, given a local application with synthetic data;
- duplication: the study left it as an open question;
- cognitive complexity: the study's complexity results were mixed between languages;
- Python dependencies;
- the comparison between generators.

## 7. Comparisons and how expectations are judged

- **Comparisons within each generator:**
  - V3 against V2 is the primary contrast, as in the study;
  - V3 against V1 and V2 against V1 are secondary.
- **Comparisons between generators** are descriptive only.
- **There is one implementation per cell,** so no statistical test is run and no difference is called significant. Values and their differences are reported as they are.
- **How an expectation is judged:**
  - it **holds in a generator** when the stated direction holds, with ties counting as holding for "lower or equal";
  - it is **supported** when it holds in both generators, **partly supported** when it holds in one, and **not supported** when it holds in neither.
- **Advisory databases change over time.** Findings are bound to the analysis date. For E1, a new advisory that affects every treatment equally does not count against the expectation; only the difference between treatments does.

## 8. Use of the results

- The results are exported with `scripts/export_results.py` into the study's `data/external/` folder. A study report then presents them next to the study's own findings.
- Agreements and disagreements are reported with the same prominence.
- The results do not alter the study's locked records, D6 or hypothesis verdicts, or the guideline classification.
- They may support proposals for guideline adjustments, which follow the study's normal validation process.

## 9. Execution

1. Publish the repository with this plan and the workflows, and push the tag `analysis-plan-v1`.
2. Run each workflow **once** from that tag. One analysis per project and tool is the budget of the free plans.
3. **Re-runs:** a run is repeated only after a technical failure that produced no results, such as a misconfigured secret or a service outage. Each re-run is recorded in `DEVIATIONS.md`. A run is never repeated because of its results.
4. **Free-plan limits:** if a limit blocks part of the analysis, that is recorded in `DEVIATIONS.md` and the rest is reported. A tool or plan is never swapped to fill the gap.
5. Export the results as soon as the runs finish, keeping the retrieval date.

## 10. Limitations

- Six implementations of one small case; one per cell.
- The tools measure static properties and known vulnerabilities, not functional correctness. Functional correctness was measured by the study's private acceptance suite.
- Default rule sets reflect the tools' own notion of quality, which overlaps only partly with the guidelines.
- The study's results were known when this plan was written, so the expectations are informed by them. The plan fixes the configuration and the judging rules before any third-party result exists.
