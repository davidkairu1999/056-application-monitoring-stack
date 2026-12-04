# Verification record

The authoring Mac is arm64 with 8 GB RAM and Python 3.12.2. Docker is absent locally. Native application HTTP and promtool checks are separate from actual containerized Prometheus/Grafana verification. The isolated Linux run below passed the complete runtime lifecycle.

## Observed isolated runtime

[Successful run 47232863675](https://github.com/davidkairu1999/056-application-monitoring-stack/actions/runs/47232863675) exercised source [`d1a53ab625535024954a737fb41e50021cd47cbb`](https://github.com/davidkairu1999/056-application-monitoring-stack/commit/d1a53ab625535024954a737fb41e50021cd47cbb). The final documentation commit and matching workflow are recorded separately in the batch checkpoint. [Machine-readable observed evidence](observed-evidence.json) and [actual terminal output](demo.txt) retain this identity.

| Check | Actual result |
| --- | --- |
| Locked install, lint/format, pip consistency | Passed |
| Python tests | 18 passed, no skips; 59/66 application statements covered, 89.39% |
| Audits | 1 runtime and 34 development distributions; zero known vulnerabilities |
| Pinned promtool | Configuration passed; 3 scenarios/7 alert assertions passed for two rules |
| Actual scraping | `up=1` and health gauge=1 |
| Work metrics | 20 requests and histogram observations; histogram sum approximately 0.202 seconds |
| Grafana API | Actual datasource `p100-prometheus`, dashboard `p100-056`, six panels and proxied PromQL `up=1` verified |
| Sustained errors | Alert fired after 32 bounded error requests; observed error ratio approximately 0.592 |
| Error recovery | Alert resolved during 48 bounded successful requests |
| Controlled service outage | Stopped owned app; `up=0` and `ServiceUnavailable` fired |
| Service recovery | Restarted app; `up=1` and availability alert resolved |
| Final teardown | No owned containers, network or named volumes remained |

Counts and timing above describe this observed synthetic run; they are not performance benchmarks or fixed future traffic requirements. The verifier only writes PASS after functional checks and cleanup succeed and writes failure evidence even if teardown fails. Its final inventory is read-only. Generated credentials, Grafana databases and Prometheus storage are excluded from artifacts; authenticated loopback calls bypass ambient HTTP proxies.

## Reviewed scans

Trivy 0.77.0 completed all configured scans. Counts are package/binary findings at scan time, not distinct CVEs:

| Scope | Findings | Fixed versions listed |
| --- | --- | --- |
| Application Dockerfile | 0 | Not applicable |
| Application image | 229: 53 HIGH, 80 MEDIUM, 87 LOW, 9 UNKNOWN | 0 |
| Prometheus image | 8: 2 HIGH, 4 MEDIUM, 2 UNKNOWN | 8 |
| Grafana image | 91: 23 HIGH, 53 MEDIUM, 11 LOW, 4 UNKNOWN | 91 |

The upstream monitoring images retain fixable findings in OS packages and bundled Go dependencies, including `golang.org/x/net`; the Grafana inventory also includes bundled plugin binaries. Those upstream binaries are consumed at pinned digests, not rebuilt in this lab. The retained findings remain disclosed despite passing runtime checks. No clean-image, comprehensive security, or exploitability assessment is claimed. Compose and Prometheus configuration were checked with their real native tools separately from the Dockerfile scan. Image caches remain on the ephemeral Docker host after container/network/volume teardown; no global prune runs.

## Limitations

This is local synthetic traffic with short demonstration windows, bounded retention and no production paging. The app's latency timer measures handling before socket output, not end-to-end user latency. Native rule-unit tests prove expression behavior on supplied series, not scraping or dashboard operation. Grafana legacy API endpoints are deprecated in version 13, although retained by this pinned version.

## Executed local results — 2026-12-03

- Hash-locked Python installation, Ruff lint/format and dependency consistency checks passed.
- Python tests: **18 passed**; measured application line coverage **89.39%** (59/66). The seven unmeasured lines are the CLI startup block.
- Real native loopback HTTP returned 200/500/400 for expected synthetic cases; exported counts, histogram data and health were observed; server thread stopped cleanly.
- Native promtool **3.16.0**: **3 rule-test scenarios / 7 alert-state assertions passed**, covering two alert rules. Its official Darwin arm64 archive SHA-256 was verified as `f7c71b553316f822bdd860a3ea527ebefb2f8e944e5b7dfd419ae2653cf3ba01`. This is a rule-unit check, not a running Prometheus server.
- Production dependency audit: **0 known vulnerabilities** among 1 locked distribution(s) with pip-audit 2.10.1.
- Actual Compose, Prometheus, Grafana and alert checks passed on the isolated Linux runner above; no local Mac Docker execution is claimed.

Additional prepublication tooling check: all 34 locked development distributions audited with zero known vulnerabilities; `pip check` passed. CI repeats both the runtime and development audits.
