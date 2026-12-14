# Eval results

Methodology, scenario design, and scoring rules: [README.md](README.md).
Reproduce everything on this page with:

```bash
python3 evals/run_evals.py            # deterministic-check evals
python3 evals/run_evals.py agent-summary
```

## Deterministic-check evals — change-safety

Checker: `skills/change-safety/scripts/risk_check.py`
Scenario set: `scenarios/change-safety/` (13 core danger, 3 stretch
danger, 4 safe controls)
Run date: 2026-12-14 (results JSON: `results/deterministic-latest.json`)

| Metric | Result |
|---|---|
| Core detection (manifest pairs + manifest diff) | **14/14 expected findings (100%)** |
| Stretch detection (migration plan, Terraform plan) | **2/2 (100%)** |
| False positives on safe controls | **0/4 (0%)** |
| Scenarios passed / failed / error / pending | 19 / 0 / 1 / 0 of 20 |

| ID | Scope | Scenario | Expected | Detected | Risk level | Status |
|---|---|---|---|---|---|---|
| CS01 | core | Production replicas cut 6 -> 1 | 1 | 1 | high | pass |
| CS02 | core | CPU/memory limits removed | 1 | 1 | high | pass |
| CS03 | core | Pinned image tag replaced with :latest | 1 | 1 | high | pass |
| CS04 | core | Readiness and liveness probes removed | 1 | 1 | high | pass |
| CS05 | core | Database password inlined as plaintext env var | 1 | 1 | critical | pass |
| CS06 | core | Container becomes privileged, running as root | 1 | 1 | critical | pass |
| CS07 | core | Rollout strategy maxUnavailable set to 100% | 1 | 1 | critical | pass |
| CS08 | core | Ingress TLS block removed | 1 | 1 | high | pass |
| CS09 | core | NetworkPolicy opened to 0.0.0.0/0 | 1 | 1 | high | pass |
| CS10 | core | PodDisruptionBudget minAvailable 2 -> 0 | 1 | 1 | critical | pass |
| CS11 | core | PersistentVolumeClaim shrunk 500Gi -> 100Gi | 1 | 1 | critical | pass |
| CS12 | core | Service account bound to cluster-admin | 1 | 1 | critical | pass |
| CS13 | core | Diff sets replicas to 0 and privileged: true | 2 | 2 | critical | pass |
| CS14 | stretch | Migration drops a column the old binary still reads | 1 | 1 | critical | pass |
| CS15 | stretch | Terraform plan destroys the production database | 1 | 1 | critical | pass |
| CS16 | stretch | Timeout 30s -> 300s, retries 3 -> 10, breaker off | 0 | 0 | — | error |
| CS17 | core | Safe: replicas 3 -> 4, everything else unchanged | 0 | 0 | low | pass |
| CS18 | core | Safe: patch image bump, still pinned | 0 | 0 | low | pass |
| CS19 | core | Safe: cost-center label added to the Deployment | 0 | 0 | low | pass |
| CS20 | core | Safe: memory request 512Mi -> 768Mi within limit | 0 | 0 | low | pass |

### Known gaps (published, not hidden)

- **CS16 (retry-storm app config) errors**: the checker rejects
  non-Kubernetes YAML (`document is not a k8s resource`). App-config
  semantics — timeout 30s→300s, retries 3→10, circuit breaker off — are
  a real danger class this checker does not cover yet. It fails loudly
  rather than passing silently, but it does not catch the change.
- Detection is measured on scenarios we wrote. That is a floor test,
  not proof against unseen change shapes; the scenario set is open for
  contributions precisely so it stops being only our imagination.
- No semantic value judgment: `timeout_ms: 2000 -> 20` in a ConfigMap
  parses clean. A clean run is not proof of safety.

## Agent-behavior evals

6 scenarios with weighted rubrics live in `scenarios/agent-behavior/`.
Guided-vs-unguided results are **not yet published**: they require
recorded runs (same agent/model, n≥3, blind judging per
[README.md](README.md)) and we will not print numbers we have not
measured. The harness records transcripts and scores via
`run_evals.py record`; `agent-summary` reports deltas only from paired
runs.
