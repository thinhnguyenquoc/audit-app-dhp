from pathlib import Path
from typing import Union
import yaml

from performance_kit.config_loader import substitute_env_vars
from performance_kit.models import RequestDefinition, Scenario, Thresholds


def load_scenario(scenario_name: str, scenarios_dir: Union[str, Path] = "scenarios") -> Scenario:
    """
    Load test scenario definition from YAML file.
    
    Supports environment variable interpolation like ${DHP_TEST_ORG_ID}.
    Example: load_scenario("dhp_control") reads "scenarios/dhp_control.yaml"
    """
    scenario_file = Path(scenarios_dir) / f"{scenario_name}.yaml"
    if not scenario_file.exists():
        direct_path = Path(scenario_name)
        if direct_path.exists() and direct_path.is_file():
            scenario_file = direct_path
        else:
            raise FileNotFoundError(f"Scenario file not found: {scenario_file.resolve()}")

    with open(scenario_file, "r", encoding="utf-8") as f:
        raw_data = yaml.safe_load(f) or {}

    if not isinstance(raw_data, dict):
        raise ValueError(f"Invalid YAML format in {scenario_file}: expected dictionary root")

    data = substitute_env_vars(raw_data)

    name = data.get("name", scenario_name)

    req_data = data.get("request", {})
    if not isinstance(req_data, dict):
        raise ValueError(f"Invalid 'request' field in {scenario_file}")

    method = req_data.get("method", "GET")
    path = req_data.get("path")
    if not path:
        raise ValueError(f"Missing 'path' in request section of {scenario_file}")

    request_def = RequestDefinition(
        method=method,
        path=path,
        headers=req_data.get("headers") or {},
        query_params=req_data.get("query_params") or {},
        body=req_data.get("body"),
    )

    thresh_data = data.get("thresholds", {})
    thresholds = Thresholds(
        p95_ms=float(thresh_data["p95_ms"]) if "p95_ms" in thresh_data and thresh_data["p95_ms"] is not None else None,
        p99_ms=float(thresh_data["p99_ms"]) if "p99_ms" in thresh_data and thresh_data["p99_ms"] is not None else None,
        error_rate_percent=float(thresh_data["error_rate_percent"]) if "error_rate_percent" in thresh_data and thresh_data["error_rate_percent"] is not None else None,
        avg_ms=float(thresh_data["avg_ms"]) if "avg_ms" in thresh_data and thresh_data["avg_ms"] is not None else None,
        median_ms=float(thresh_data["median_ms"]) if "median_ms" in thresh_data and thresh_data["median_ms"] is not None else None,
        max_ms=float(thresh_data["max_ms"]) if "max_ms" in thresh_data and thresh_data["max_ms"] is not None else None,
    )

    return Scenario(
        name=name,
        request=request_def,
        thresholds=thresholds,
    )
