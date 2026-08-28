import os
from pathlib import Path
import re
from typing import Any, Union
import yaml

from performance_kit.models import EnvironmentConfig


def substitute_env_vars(obj: Any) -> Any:
    """Recursively replace ${VAR_NAME} or $VAR_NAME in strings with environment variables."""
    if isinstance(obj, str):
        def replace_match(match):
            var_name = match.group(1) or match.group(2)
            return os.environ.get(var_name, "")
        
        # Matches ${VAR_NAME} or $VAR_NAME
        pattern = r'\$\{(\w+)\}|\$(\w+)'
        return re.sub(pattern, replace_match, obj)
    elif isinstance(obj, dict):
        return {k: substitute_env_vars(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [substitute_env_vars(item) for item in obj]
    return obj


def load_config(env_name: str, config_dir: Union[str, Path] = "config") -> EnvironmentConfig:
    """
    Load environment configuration from YAML file.
    
    Supports environment variable interpolation like ${DHP_PERF_TOKEN}.
    Example: load_config("dhp_local") reads "config/dhp_local.yaml"
    """
    config_path = Path(config_dir) / f"{env_name}.yaml"
    if not config_path.exists():
        direct_path = Path(env_name)
        if direct_path.exists() and direct_path.is_file():
            config_path = direct_path
        else:
            raise FileNotFoundError(f"Configuration file not found: {config_path.resolve()}")

    with open(config_path, "r", encoding="utf-8") as f:
        raw_data = yaml.safe_load(f) or {}

    if not isinstance(raw_data, dict):
        raise ValueError(f"Invalid YAML format in {config_path}: expected dictionary root")

    data = substitute_env_vars(raw_data)

    environment = data.get("environment", env_name)
    base_url = data.get("base_url")
    if not base_url:
        raise ValueError(f"Missing required 'base_url' in {config_path}")

    # Remove trailing slash for consistent URL joining
    base_url = base_url.rstrip("/")
    default_headers = data.get("default_headers", {})

    # Support auth block with Bearer token from env or config
    auth_data = data.get("auth")
    if isinstance(auth_data, dict):
        auth_type = auth_data.get("type", "").lower()
        if auth_type == "bearer":
            token_env = auth_data.get("token_env")
            token = os.environ.get(token_env, "") if token_env else auth_data.get("token", "")
            if token and "Authorization" not in default_headers:
                default_headers["Authorization"] = f"Bearer {token}" if not token.startswith("Bearer ") else token

    return EnvironmentConfig(
        environment=environment,
        base_url=base_url,
        default_headers=default_headers if isinstance(default_headers, dict) else {},
    )
