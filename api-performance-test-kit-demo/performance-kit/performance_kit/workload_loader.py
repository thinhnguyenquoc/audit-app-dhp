import re
from pathlib import Path
from typing import Union
import yaml

from performance_kit.models import Workload


def parse_duration_to_seconds(duration_str: Union[str, int, float]) -> int:
    """
    Parse a duration string like '10s', '1m', '2h', '30' into total seconds.
    """
    if isinstance(duration_str, (int, float)):
        return int(duration_str)

    s = str(duration_str).strip()
    match = re.match(r"^(\d+)\s*([smh]?)$", s, re.IGNORECASE)
    if not match:
        raise ValueError(f"Invalid duration format: '{duration_str}'. Examples: '10s', '1m', '60'")

    value, unit = match.groups()
    val = int(value)
    unit = unit.lower()

    if unit == "m":
        return val * 60
    elif unit == "h":
        return val * 3600
    else:  # 's' or ''
        return val


def load_workload(workload_name: str, workloads_dir: Union[str, Path] = "workloads") -> Workload:
    """
    Load workload profile definition from YAML file.
    
    Example: load_workload("baseline") reads "workloads/baseline.yaml"
    """
    workload_file = Path(workloads_dir) / f"{workload_name}.yaml"
    if not workload_file.exists():
        direct_path = Path(workload_name)
        if direct_path.exists() and direct_path.is_file():
            workload_file = direct_path
        else:
            raise FileNotFoundError(f"Workload file not found: {workload_file.resolve()}")

    with open(workload_file, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML format in {workload_file}: expected dictionary root")

    name = data.get("name", workload_name)
    users = data.get("users")
    spawn_rate = data.get("spawn_rate")
    duration = data.get("duration")

    if users is None or users <= 0:
        raise ValueError(f"Missing or invalid 'users' in {workload_file}: must be > 0")
    if spawn_rate is None or spawn_rate <= 0:
        raise ValueError(f"Missing or invalid 'spawn_rate' in {workload_file}: must be > 0")
    if duration is None:
        raise ValueError(f"Missing 'duration' in {workload_file}")

    duration_seconds = parse_duration_to_seconds(duration)

    return Workload(
        name=name,
        users=int(users),
        spawn_rate=float(spawn_rate),
        duration=str(duration),
        duration_seconds=duration_seconds,
    )
