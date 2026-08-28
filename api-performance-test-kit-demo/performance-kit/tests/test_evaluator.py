import pytest

from performance_kit.evaluator import evaluate
from performance_kit.models import PerformanceResult, Thresholds


def make_result(p95_ms=250.0, p99_ms=450.0, error_rate=0.0, avg_ms=200.0, median_ms=190.0, requests=1000, failures=0):
    return PerformanceResult(
        scenario="test_scenario",
        workload="test_workload",
        engine="test_engine",
        requests=requests,
        failures=failures,
        error_rate_percent=error_rate,
        avg_ms=avg_ms,
        median_ms=median_ms,
        p95_ms=p95_ms,
        p99_ms=p99_ms,
        rps=50.0,
        min_ms=10.0,
        max_ms=500.0,
    )


def test_evaluate_pass():
    thresholds = Thresholds(
        p95_ms=500.0,
        p99_ms=1000.0,
        error_rate_percent=0.1,
    )
    result = make_result(p95_ms=250.0, p99_ms=450.0, error_rate=0.0)
    evaluation = evaluate(result, thresholds)

    assert evaluation.passed is True
    assert evaluation.status == "PASS"
    assert len(evaluation.checks) == 3
    assert all(c.passed for c in evaluation.checks)


def test_evaluate_p95_fail():
    thresholds = Thresholds(
        p95_ms=200.0,
        p99_ms=1000.0,
        error_rate_percent=0.1,
    )
    result = make_result(p95_ms=250.0, p99_ms=450.0, error_rate=0.0)
    evaluation = evaluate(result, thresholds)

    assert evaluation.passed is False
    assert evaluation.status == "FAIL"
    
    p95_check = next(c for c in evaluation.checks if c.metric == "P95 Latency")
    assert p95_check.passed is False


def test_evaluate_p99_fail():
    thresholds = Thresholds(
        p95_ms=500.0,
        p99_ms=400.0,
        error_rate_percent=0.1,
    )
    result = make_result(p95_ms=250.0, p99_ms=450.0, error_rate=0.0)
    evaluation = evaluate(result, thresholds)

    assert evaluation.passed is False
    assert evaluation.status == "FAIL"

    p99_check = next(c for c in evaluation.checks if c.metric == "P99 Latency")
    assert p99_check.passed is False


def test_evaluate_error_rate_fail():
    thresholds = Thresholds(
        p95_ms=500.0,
        p99_ms=1000.0,
        error_rate_percent=0.1,
    )
    result = make_result(p95_ms=250.0, p99_ms=450.0, error_rate=0.5, failures=5)
    evaluation = evaluate(result, thresholds)

    assert evaluation.passed is False
    assert evaluation.status == "FAIL"

    err_check = next(c for c in evaluation.checks if c.metric == "Error Rate")
    assert err_check.passed is False


def test_evaluate_exact_boundary_pass():
    thresholds = Thresholds(
        p95_ms=500.0,
        p99_ms=1000.0,
        error_rate_percent=0.1,
    )
    result = make_result(p95_ms=500.0, p99_ms=1000.0, error_rate=0.1)
    evaluation = evaluate(result, thresholds)

    assert evaluation.passed is True
    assert evaluation.status == "PASS"
