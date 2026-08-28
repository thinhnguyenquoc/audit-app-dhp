#!/usr/bin/env python3
"""
API Performance Test Kit CLI Entrypoint
"""

import argparse
from datetime import datetime
from pathlib import Path
import sys

from performance_kit.config_loader import load_config
from performance_kit.engines import LocustEngine
from performance_kit.evaluator import evaluate
from performance_kit.reporter import (
    compare_with_baseline,
    format_console_report,
    save_csv_report,
    save_json_report,
    save_summary_report,
)
from performance_kit.scenario_loader import load_scenario
from performance_kit.workload_loader import load_workload


AVAILABLE_ENGINES = {
    "locust": LocustEngine,
}


def parse_args():
    parser = argparse.ArgumentParser(
        description="API Performance Test Kit Runner",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--env",
        default="local",
        help="Environment name or config file path (e.g. 'local' for config/local.yaml)",
    )
    parser.add_argument(
        "--scenario",
        required=True,
        help="Scenario name or YAML file path (e.g. 'fast', 'medium', 'slow', 'random', 'health')",
    )
    parser.add_argument(
        "--workload",
        required=True,
        help="Workload name or YAML file path (e.g. 'smoke', 'baseline', 'normal', 'stress')",
    )
    parser.add_argument(
        "--engine",
        default="locust",
        choices=list(AVAILABLE_ENGINES.keys()),
        help="Load test engine adapter to use",
    )
    parser.add_argument(
        "--compare",
        default=None,
        help="Optional path to a baseline result.json for diff comparison",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Custom output directory for artifacts (defaults to results/<timestamp>)",
    )
    parser.add_argument(
        "--config-dir",
        default="config",
        help="Directory containing environment configs",
    )
    parser.add_argument(
        "--scenarios-dir",
        default="scenarios",
        help="Directory containing scenario YAMLs",
    )
    parser.add_argument(
        "--workloads-dir",
        default="workloads",
        help="Directory containing workload YAMLs",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    # 1. Load Configurations
    try:
        env_config = load_config(args.env, config_dir=args.config_dir)
        scenario = load_scenario(args.scenario, scenarios_dir=args.scenarios_dir)
        workload = load_workload(args.workload, workloads_dir=args.workloads_dir)
    except Exception as e:
        print(f"\n[ERROR] Configuration Loading Failed: {e}", file=sys.stderr)
        sys.exit(2)

    # 2. Prepare Output Directory
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    if args.output_dir:
        output_dir = Path(args.output_dir)
    else:
        output_dir = Path("results") / timestamp
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n>>> Starting Performance Test: Scenario '{scenario.name}' with Workload '{workload.name}' using '{args.engine}' engine...")
    print(f">>> Target URL: {env_config.base_url}{scenario.request.path}")
    print(f">>> Workload Profile: {workload.users} users, {workload.spawn_rate} spawn/s, {workload.duration} duration\n")

    # 3. Instantiate Engine
    engine_cls = AVAILABLE_ENGINES[args.engine]
    engine = engine_cls()

    # 4. Execute Engine
    try:
        result = engine.run(
            scenario=scenario,
            workload=workload,
            environment=env_config,
            output_dir=output_dir,
        )
    except Exception as e:
        print(f"\n[ERROR] Test Execution Failed: {e}", file=sys.stderr)
        sys.exit(3)

    # 5. Evaluate Thresholds
    evaluation = evaluate(result, scenario.thresholds)

    # 6. Save Reports
    json_path = output_dir / "result.json"
    csv_path = output_dir / "result.csv"
    summary_path = output_dir / "summary.txt"

    save_json_report(result, evaluation, json_path)
    save_csv_report(result, evaluation, csv_path)
    save_summary_report(result, evaluation, summary_path)

    # 7. Print Console Summary
    report_text = format_console_report(result, evaluation)
    print(report_text)

    # 8. Optional Baseline Comparison
    if args.compare:
        comparison_report = compare_with_baseline(result, args.compare)
        print(comparison_report)

    print(f"\nSaved Reports to:\n  - {json_path}\n  - {csv_path}\n  - {summary_path}\n")

    # Exit code: 0 if PASS, 1 if FAIL
    sys.exit(0 if evaluation.passed else 1)


if __name__ == "__main__":
    main()
