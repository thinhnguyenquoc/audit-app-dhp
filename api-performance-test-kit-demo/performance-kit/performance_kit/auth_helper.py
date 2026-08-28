import os
import sys
import time
from typing import Optional, Tuple
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def get_auth_token(
    base_url: str = "https://localhost:7220",
    username: Optional[str] = None,
    password: Optional[str] = None,
) -> str:
    """
    Authenticate against DHP API using credentials from environment variables.
    Returns JWT access token string in memory. Never writes token to disk.
    """
    user = username or os.environ.get("DHP_PERF_USERNAME")
    pwd = password or os.environ.get("DHP_PERF_PASSWORD")
    
    if not user or not pwd:
        raise KeyError("Environment variables DHP_PERF_USERNAME and DHP_PERF_PASSWORD must be set.")
    
    login_url = f"{base_url.rstrip('/')}/Account/login"
    payload = {
        "username": user,
        "password": pwd,
        "sourceRefId": 3838
    }

    session = requests.Session()
    session.verify = False

    resp = session.post(login_url, json=payload, headers={"Content-Type": "application/json"})
    if resp.status_code != 200:
        raise RuntimeError(f"Authentication failed (HTTP {resp.status_code}): {resp.text[:200]}")

    data = resp.json()
    token = data.get("accessToken")
    if not token:
        raise RuntimeError("Login succeeded but no accessToken in response payload")

    return token

def run_warmup(
    url: str,
    headers: dict,
    params: Optional[dict] = None,
    count: int = 10,
) -> Tuple[float, float, float]:
    """
    Execute N warm-up requests.
    Returns (min_ms, avg_ms, max_ms).
    """
    session = requests.Session()
    session.verify = False

    latencies = []
    for _ in range(count):
        t0 = time.perf_counter()
        resp = session.get(url, headers=headers, params=params)
        lat = (time.perf_counter() - t0) * 1000.0
        if resp.status_code != 200:
            raise RuntimeError(f"Warmup request failed with HTTP {resp.status_code}: {resp.text[:200]}")
        latencies.append(lat)

    return min(latencies), sum(latencies) / len(latencies), max(latencies)

if __name__ == "__main__":
    try:
        tok = get_auth_token()
        print("AUTH_SUCCESS")
    except Exception as ex:
        print(f"AUTH_ERROR: {ex}", file=sys.stderr)
        sys.exit(1)
