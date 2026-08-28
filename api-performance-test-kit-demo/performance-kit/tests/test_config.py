import os
import pytest
from pathlib import Path

from performance_kit.config_loader import load_config, substitute_env_vars
from performance_kit.scenario_loader import load_scenario
from performance_kit.workload_loader import load_workload, parse_duration_to_seconds


def test_parse_duration_to_seconds():
    assert parse_duration_to_seconds("10s") == 10
    assert parse_duration_to_seconds("30") == 30
    assert parse_duration_to_seconds("2m") == 120
    assert parse_duration_to_seconds("1h") == 3600
    assert parse_duration_to_seconds(45) == 45

    with pytest.raises(ValueError):
        parse_duration_to_seconds("invalid_duration")


def test_substitute_env_vars():
    os.environ["TEST_VAR"] = "abc123"
    assert substitute_env_vars("${TEST_VAR}") == "abc123"
    assert substitute_env_vars("prefix_${TEST_VAR}_suffix") == "prefix_abc123_suffix"
    assert substitute_env_vars({"key": "${TEST_VAR}"}) == {"key": "abc123"}
    assert substitute_env_vars(["${TEST_VAR}"]) == ["abc123"]


def test_load_config_valid():
    config = load_config("local", config_dir="config")
    assert config.environment == "local"
    assert config.base_url == "http://localhost:5000"
    assert config.default_headers.get("Accept") == "application/json"


def test_load_config_dhp_local():
    os.environ["DHP_PERF_TOKEN"] = "sample_test_token"
    config = load_config("dhp_local", config_dir="config")
    assert config.environment == "dhp_local"
    assert config.base_url == "https://localhost:7220"
    assert config.default_headers.get("Authorization") == "Bearer sample_test_token"


def test_load_config_missing():
    with pytest.raises(FileNotFoundError):
        load_config("non_existent_env", config_dir="config")


def test_load_scenarios():
    scenarios = ["health", "fast", "medium", "slow", "random", "dhp_control", "dhp_light", "dhp_typical", "dhp_heavy"]
    for s_name in scenarios:
        scenario = load_scenario(s_name, scenarios_dir="scenarios")
        assert scenario.name is not None
        assert scenario.request.path.startswith("/")
        assert scenario.request.method == "GET"
        assert scenario.thresholds.p95_ms is not None
        assert scenario.thresholds.error_rate_percent is not None


def test_load_scenario_custom_thresholds():
    medium = load_scenario("medium", scenarios_dir="scenarios")
    assert medium.name == "medium_api"
    assert medium.thresholds.p95_ms == 500.0
    assert medium.thresholds.p99_ms == 1000.0
    assert medium.thresholds.error_rate_percent == 0.1


def test_load_workloads():
    workloads = [
        ("smoke", 1, 1.0, 10),
        ("baseline", 5, 1.0, 30),
        ("normal", 25, 5.0, 60),
        ("stress", 100, 10.0, 60),
    ]
    for w_name, expected_users, expected_spawn, expected_seconds in workloads:
        workload = load_workload(w_name, workloads_dir="workloads")
        assert workload.users == expected_users
        assert workload.spawn_rate == expected_spawn
        assert workload.duration_seconds == expected_seconds
