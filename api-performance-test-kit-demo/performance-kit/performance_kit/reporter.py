import csv
import json
from pathlib import Path
from typing import Optional, Union

from performance_kit.models import EvaluationResult, PerformanceResult


def format_console_report(result: PerformanceResult, evaluation: EvaluationResult) -> str:
    """Format human-readable summary report for console display."""
    lines = [
        "=" * 56,
        "              API PERFORMANCE RESULT              ",
        "=" * 56,
        f"Scenario   : {result.scenario}",
        f"Workload   : {result.workload}",
        f"Engine     : {result.engine}",
        "-" * 56,
        f"Requests   : {result.requests:,}",
        f"Failures   : {result.failures:,} ({result.error_rate_percent:.2f}%)",
        f"Throughput : {result.rps:.2f} req/s",
        "-" * 56,
        f"Min Latency: {result.min_ms:.1f} ms",
        f"Average    : {result.avg_ms:.1f} ms",
        f"Median(p50): {result.median_ms:.1f} ms",
        f"P95        : {result.p95_ms:.1f} ms",
        f"P99        : {result.p99_ms:.1f} ms",
        f"Max Latency: {result.max_ms:.1f} ms",
        "-" * 56,
        "Threshold Evaluation:",
    ]

    if not evaluation.checks:
        lines.append("  (No threshold rules configured)")
    else:
        for check in evaluation.checks:
            status_tag = "[PASS]" if check.passed else "[FAIL]"
            check_str = f"  {check.metric:<16}: {check.actual:.1f}{check.unit} / {check.threshold:.1f}{check.unit}"
            lines.append(f"{check_str:<46} {status_tag}")

    lines.extend([
        "=" * 56,
        f"OVERALL STATUS: {evaluation.status}",
        "=" * 56,
    ])
    return "\n".join(lines)


def save_json_report(result: PerformanceResult, evaluation: EvaluationResult, output_path: Union[str, Path]) -> None:
    """Save standard performance result and evaluation details to JSON."""
    data = {
        **result.to_dict(),
        "status": evaluation.status,
        "passed": evaluation.passed,
        "threshold_evaluations": evaluation.to_dict()["checks"],
    }
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def save_csv_report(result: PerformanceResult, evaluation: EvaluationResult, output_path: Union[str, Path]) -> None:
    """Save performance result metrics to CSV."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    
    headers = [
        "scenario", "workload", "engine", "requests", "failures",
        "error_rate_percent", "rps", "avg_ms", "median_ms",
        "p95_ms", "p99_ms", "min_ms", "max_ms", "status"
    ]
    
    row = [
        result.scenario,
        result.workload,
        result.engine,
        result.requests,
        result.failures,
        round(result.error_rate_percent, 2),
        round(result.rps, 2),
        round(result.avg_ms, 2),
        round(result.median_ms, 2),
        round(result.p95_ms, 2),
        round(result.p99_ms, 2),
        round(result.min_ms, 2),
        round(result.max_ms, 2),
        evaluation.status,
    ]
    
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerow(row)


def save_summary_report(result: PerformanceResult, evaluation: EvaluationResult, output_path: Union[str, Path]) -> None:
    """Save plain text summary report."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = format_console_report(result, evaluation)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content + "\n")


def compare_with_baseline(current: PerformanceResult, baseline_file: Union[str, Path]) -> str:
    """Compare current performance results with a previous baseline result.json."""
    baseline_path = Path(baseline_file)
    if not baseline_path.exists():
        return f"Baseline file not found: {baseline_path}"

    with open(baseline_path, "r", encoding="utf-8") as f:
        base_data = json.load(f)

    lines = [
        "",
        "=" * 56,
        "             BASELINE COMPARISON REPORT           ",
        "=" * 56,
        f"Baseline Source: {baseline_path}",
        "-" * 56,
    ]

    def diff_metric(label: str, base_val: float, curr_val: float, unit: str = "ms", higher_is_better: bool = False):
        if base_val == 0:
            diff_pct = 0.0
        else:
            diff_pct = ((curr_val - base_val) / base_val) * 100.0
            
        sign = "+" if diff_pct > 0 else ""
        diff_str = f"{sign}{diff_pct:.1f}%"
        
        # Determine improvement vs regression
        if higher_is_better:
            improved = curr_val >= base_val
        else:
            improved = curr_val <= base_val

        status = "IMPROVED" if (improved and abs(diff_pct) >= 1.0) else ("REGRESSED" if (not improved and abs(diff_pct) >= 1.0) else "NEUTRAL")
        
        lines.append(f"{label:<16}: Baseline {base_val:.1f}{unit} -> Current {curr_val:.1f}{unit} ({diff_str}) [{status}]")

    diff_metric("Average Latency", base_data.get("avg_ms", 0), current.avg_ms, "ms", False)
    diff_metric("Median (p50)", base_data.get("median_ms", 0), current.median_ms, "ms", False)
    diff_metric("P95 Latency", base_data.get("p95_ms", 0), current.p95_ms, "ms", False)
    diff_metric("P99 Latency", base_data.get("p99_ms", 0), current.p99_ms, "ms", False)
    diff_metric("Throughput (RPS)", base_data.get("rps", 0), current.rps, " rps", True)

    lines.append("=" * 56)
    return "\n".join(lines)
