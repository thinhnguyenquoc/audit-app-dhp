# API Performance Test Kit Demo

An architecture-first demonstration project for API performance testing with Python and ASP.NET Core 8.

## Project Structure

```text
api-performance-test-kit-demo/
├── demo-api/              # ASP.NET Core 8 minimal target API
│   ├── DemoApi.csproj
│   ├── Program.cs
│   └── appsettings.json
│
└── performance-kit/       # Python performance testing toolkit
    ├── config/            # Environment configurations (e.g. local.yaml)
    ├── scenarios/         # Engine-agnostic scenario specifications (YAML)
    ├── workloads/         # Engine-agnostic workload profiles (YAML)
    ├── performance_kit/   # Core architecture package
    │   ├── models.py
    │   ├── config_loader.py
    │   ├── scenario_loader.py
    │   ├── workload_loader.py
    │   ├── evaluator.py
    │   ├── reporter.py
    │   └── engines/       # Pluggable load engine adapters
    │       ├── base.py
    │       └── locust_engine.py
    ├── generated/         # Engine-generated runners
    ├── results/           # Run artifacts (JSON, CSV, summary logs)
    ├── tests/             # Unit tests
    ├── run_perf.py        # CLI entrypoint
    ├── requirements.txt
    └── README.md
```

## Quick Start

1. **Start Target API:**
   ```bash
   cd demo-api
   dotnet run
   ```

2. **Run Performance Kit:**
   ```bash
   cd performance-kit
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   python run_perf.py --env local --scenario fast --workload smoke
   ```
