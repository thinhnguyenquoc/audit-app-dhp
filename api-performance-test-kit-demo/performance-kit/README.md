# API Performance Test Kit Demo (`performance-kit`)

A clean, decoupled API performance testing toolkit in Python.

## 1. Architectural Philosophy

This kit decouples performance testing into 5 distinct layers:

```text
               ┌─────────────────────┐
               │    Scenario YAML    │  (Endpoint, Method, Headers, Thresholds)
               └──────────┬──────────┘
                          │
                          ▼
               ┌─────────────────────┐
               │     Core Models     │  (Pure Python Dataclasses)
               └──────────┬──────────┘
         ┌────────────────┼────────────────┐
         ▼                ▼                ▼
   ┌───────────┐    ┌───────────┐    ┌───────────┐
   │ Workload  │    │ Evaluator │    │ Reporter  │
   │  Profiles │    │ (PASS/FAIL│    │(JSON, CSV,│
   └───────────┘    │  rules)   │    │  Console) │
                    └─────▲─────┘    └─────▲─────┘
                          │                │
                          └────────┬───────┘
                                   │
                     ┌─────────────┴─────────────┐
                     │ Engine-Agnostic Results   │
                     │   (PerformanceResult)     │
                     └─────────────▲─────────────┘
                                   │
                     ┌─────────────┴─────────────┐
                     │   Engine Adapter Layer    │
                     │    (e.g., LocustEngine)   │
                     └───────────────────────────┘
```

### Why this matters:
- **No Vendor Lock-in**: Neither test scenarios, workloads, nor thresholds depend on Locust.
- **Pluggable Engines**: You can add `k6`, `JMeter`, or `Vegeta` engine adapters by subclassing `LoadEngine` without modifying existing scenarios or reporters.
- **Automated CI/CD Quality Gates**: Built-in threshold evaluations return clean exit codes (`0` for `PASS`, `1` for `FAIL`).

---

## 2. Prerequisites

- **.NET 8 SDK** (or later) for the target demo API.
- **Python >= 3.11**

---

## 3. Setup Target Demo API

The demo target API is located in `demo-api/`.

### Development run:
```bash
cd demo-api
dotnet run
```

> [!IMPORTANT]
> **Production / Benchmark Note**:
> For accurate benchmarking without development overhead (debug symbols, logger overhead), always compile and run a Release build:
> ```bash
> dotnet publish -c Release -o ./publish
> dotnet ./publish/DemoApi.dll
> ```

The API exposes the following endpoints on `http://localhost:5000`:
- `GET /api/health` -> Instant HTTP 200 `{ "status": "ok" }`
- `GET /api/fast` -> ~20ms response delay
- `GET /api/medium` -> ~200ms response delay
- `GET /api/slow` -> ~1000ms response delay
- `GET /api/random` -> Random delay (50ms - 1500ms) to illustrate latency distributions (p50, p95, p99)

---

## 4. Setup Python Performance Kit

### Create virtual environment & install dependencies:
```bash
cd performance-kit

# Create virtual environment
python -m venv .venv

# Activate virtual environment:
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Windows (cmd):
.venv\Scripts\activate.bat
# Linux/macOS:
source .venv/bin/activate

# Install requirements
pip install -r requirements.txt
```

---

## 5. Running Tests

The CLI entrypoint is `run_perf.py`.

### Test 1: Smoke Test (Fast API)
```bash
python run_perf.py --env local --scenario fast --workload smoke
```

### Test 2: Baseline Test (Medium API)
```bash
python run_perf.py --env local --scenario medium --workload baseline
```

### Test 3: Stress Test (Random Latency API, 100 Users)
```bash
python run_perf.py --env local --scenario random --workload stress
```

### Test 4: Custom Output Directory & Comparison
```bash
# Save baseline
python run_perf.py --env local --scenario medium --workload baseline --output-dir results/baseline

# Run current and compare against baseline
python run_perf.py --env local --scenario medium --workload baseline --compare results/baseline/result.json
```

---

## 6. Output Artifacts

Every test execution automatically generates structured artifacts under `results/<timestamp>/`:
- `result.json`: Machine-readable performance metrics and threshold checks.
- `result.csv`: CSV export suitable for data processing / ingestion.
- `summary.txt`: Plain text ASCII summary of the test run.
- `locust/`: Raw engine logs and execution statistics (`report_stats.csv`, `report_failures.csv`, `locust_output.log`).

---

## 7. Running Unit Tests

Run unit tests (which execute completely isolated from load engines):

```bash
pytest
```
