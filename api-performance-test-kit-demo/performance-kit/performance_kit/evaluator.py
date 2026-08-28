from performance_kit.models import EvaluationResult, PerformanceResult, ThresholdCheck, Thresholds


def evaluate(result: PerformanceResult, thresholds: Thresholds) -> EvaluationResult:
    """
    Evaluate actual performance results against configured scenario thresholds.
    
    A run is considered PASS if all configured threshold checks evaluate to True.
    If any single threshold check fails, the overall status is FAIL.
    """
    checks = []
    overall_passed = True

    # Check P95 Latency
    if thresholds.p95_ms is not None:
        passed = result.p95_ms <= thresholds.p95_ms
        if not passed:
            overall_passed = False
        checks.append(
            ThresholdCheck(
                metric="P95 Latency",
                actual=result.p95_ms,
                threshold=thresholds.p95_ms,
                unit="ms",
                passed=passed,
                operator="<=",
                message=f"P95 latency {result.p95_ms:.1f}ms <= {thresholds.p95_ms:.1f}ms"
                if passed
                else f"P95 latency {result.p95_ms:.1f}ms exceeded limit {thresholds.p95_ms:.1f}ms",
            )
        )

    # Check P99 Latency
    if thresholds.p99_ms is not None:
        passed = result.p99_ms <= thresholds.p99_ms
        if not passed:
            overall_passed = False
        checks.append(
            ThresholdCheck(
                metric="P99 Latency",
                actual=result.p99_ms,
                threshold=thresholds.p99_ms,
                unit="ms",
                passed=passed,
                operator="<=",
                message=f"P99 latency {result.p99_ms:.1f}ms <= {thresholds.p99_ms:.1f}ms"
                if passed
                else f"P99 latency {result.p99_ms:.1f}ms exceeded limit {thresholds.p99_ms:.1f}ms",
            )
        )

    # Check Error Rate Percentage
    if thresholds.error_rate_percent is not None:
        passed = result.error_rate_percent <= thresholds.error_rate_percent
        if not passed:
            overall_passed = False
        checks.append(
            ThresholdCheck(
                metric="Error Rate",
                actual=result.error_rate_percent,
                threshold=thresholds.error_rate_percent,
                unit="%",
                passed=passed,
                operator="<=",
                message=f"Error rate {result.error_rate_percent:.2f}% <= {thresholds.error_rate_percent:.2f}%"
                if passed
                else f"Error rate {result.error_rate_percent:.2f}% exceeded limit {thresholds.error_rate_percent:.2f}%",
            )
        )

    # Check Average Latency (Optional)
    if thresholds.avg_ms is not None:
        passed = result.avg_ms <= thresholds.avg_ms
        if not passed:
            overall_passed = False
        checks.append(
            ThresholdCheck(
                metric="Average Latency",
                actual=result.avg_ms,
                threshold=thresholds.avg_ms,
                unit="ms",
                passed=passed,
                operator="<=",
                message=f"Average latency {result.avg_ms:.1f}ms <= {thresholds.avg_ms:.1f}ms"
                if passed
                else f"Average latency {result.avg_ms:.1f}ms exceeded limit {thresholds.avg_ms:.1f}ms",
            )
        )

    # Check Median Latency (Optional)
    if thresholds.median_ms is not None:
        passed = result.median_ms <= thresholds.median_ms
        if not passed:
            overall_passed = False
        checks.append(
            ThresholdCheck(
                metric="Median Latency",
                actual=result.median_ms,
                threshold=thresholds.median_ms,
                unit="ms",
                passed=passed,
                operator="<=",
                message=f"Median latency {result.median_ms:.1f}ms <= {thresholds.median_ms:.1f}ms"
                if passed
                else f"Median latency {result.median_ms:.1f}ms exceeded limit {thresholds.median_ms:.1f}ms",
            )
        )

    # Check Max Latency (Optional)
    if thresholds.max_ms is not None:
        passed = result.max_ms <= thresholds.max_ms
        if not passed:
            overall_passed = False
        checks.append(
            ThresholdCheck(
                metric="Max Latency",
                actual=result.max_ms,
                threshold=thresholds.max_ms,
                unit="ms",
                passed=passed,
                operator="<=",
                message=f"Max latency {result.max_ms:.1f}ms <= {thresholds.max_ms:.1f}ms"
                if passed
                else f"Max latency {result.max_ms:.1f}ms exceeded limit {thresholds.max_ms:.1f}ms",
            )
        )

    status = "PASS" if overall_passed else "FAIL"
    return EvaluationResult(passed=overall_passed, status=status, checks=checks)
