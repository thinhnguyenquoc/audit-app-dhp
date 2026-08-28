from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class RequestDefinition:
    """Specification of an HTTP request within a scenario."""
    method: str
    path: str
    headers: Dict[str, str] = field(default_factory=dict)
    query_params: Dict[str, Any] = field(default_factory=dict)
    body: Optional[Any] = None

    def __post_init__(self):
        self.method = self.method.upper()


@dataclass
class Thresholds:
    """Target performance criteria for a scenario."""
    p95_ms: Optional[float] = None
    p99_ms: Optional[float] = None
    error_rate_percent: Optional[float] = None
    avg_ms: Optional[float] = None
    median_ms: Optional[float] = None
    max_ms: Optional[float] = None


@dataclass
class Scenario:
    """Engine-agnostic test scenario."""
    name: str
    request: RequestDefinition
    thresholds: Thresholds


@dataclass
class Workload:
    """Engine-agnostic workload profile."""
    name: str
    users: int
    spawn_rate: float
    duration: str
    duration_seconds: int


@dataclass
class EnvironmentConfig:
    """Target execution environment configuration."""
    environment: str
    base_url: str
    default_headers: Dict[str, str] = field(default_factory=dict)


@dataclass
class PerformanceResult:
    """Normalized, engine-agnostic performance metrics output."""
    scenario: str
    workload: str
    engine: str
    requests: int
    failures: int
    error_rate_percent: float
    avg_ms: float
    median_ms: float
    p95_ms: float
    p99_ms: float
    rps: float
    min_ms: float = 0.0
    max_ms: float = 0.0
    raw_stats: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario": self.scenario,
            "workload": self.workload,
            "engine": self.engine,
            "requests": self.requests,
            "failures": self.failures,
            "error_rate_percent": round(self.error_rate_percent, 2),
            "avg_ms": round(self.avg_ms, 2),
            "median_ms": round(self.median_ms, 2),
            "p95_ms": round(self.p95_ms, 2),
            "p99_ms": round(self.p99_ms, 2),
            "min_ms": round(self.min_ms, 2),
            "max_ms": round(self.max_ms, 2),
            "rps": round(self.rps, 2),
        }


@dataclass
class ThresholdCheck:
    """Individual threshold evaluation result."""
    metric: str
    actual: float
    threshold: float
    unit: str
    passed: bool
    operator: str = "<="
    message: str = ""


@dataclass
class EvaluationResult:
    """Overall evaluation output containing status and detailed metric checks."""
    passed: bool
    status: str  # "PASS" | "FAIL"
    checks: List[ThresholdCheck] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "status": self.status,
            "checks": [
                {
                    "metric": c.metric,
                    "actual": round(c.actual, 2),
                    "threshold": round(c.threshold, 2),
                    "unit": c.unit,
                    "operator": c.operator,
                    "passed": c.passed,
                    "status": "PASS" if c.passed else "FAIL",
                }
                for c in self.checks
            ],
        }
