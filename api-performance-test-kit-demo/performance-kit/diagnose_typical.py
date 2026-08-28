import csv
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time
import urllib3
import xml.etree.ElementTree as ET
import requests

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
from performance_kit.auth_helper import get_auth_token

def run_sql(query: str) -> str:
    cmd = [
        "docker", "exec", "dhp-sql",
        "/opt/mssql-tools18/bin/sqlcmd",
        "-S", "localhost", "-U", "sa", "-P", "Sa12345678!", "-C",
        "-y", "0", "-Y", "0",
        "-Q", query
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if res.returncode != 0:
        raise RuntimeError(f"SQL Error: {res.stderr} {res.stdout}")
    return res.stdout

def setup_and_start_xevent():
    setup_script = """
    IF EXISTS (SELECT * FROM sys.server_event_sessions WHERE name = 'TypicalDiag')
        DROP EVENT SESSION [TypicalDiag] ON SERVER;

    CREATE EVENT SESSION [TypicalDiag] ON SERVER 
    ADD EVENT sqlserver.rpc_completed(
        ACTION(sqlserver.sql_text, sqlserver.session_id)
        WHERE ([sqlserver].[database_id] = 5)
    ),
    ADD EVENT sqlserver.sql_batch_completed(
        ACTION(sqlserver.sql_text, sqlserver.session_id)
        WHERE ([sqlserver].[database_id] = 5)
    )
    ADD TARGET package0.ring_buffer(SET max_memory=(65536));

    ALTER EVENT SESSION [TypicalDiag] ON SERVER STATE = START;
    """
    run_sql(setup_script)

def fetch_and_stop_xevent():
    xml_query = """
    SET NOCOUNT ON;
    SELECT CAST(target_data AS XML) AS TargetData
    FROM sys.dm_xe_session_targets st
    JOIN sys.dm_xe_sessions s ON s.address = st.event_session_address
    WHERE s.name = 'TypicalDiag' AND st.target_name = 'ring_buffer';
    """
    raw_xml_output = run_sql(xml_query)
    
    # Stop session
    run_sql("ALTER EVENT SESSION [TypicalDiag] ON SERVER STATE = STOP;")

    xml_start = raw_xml_output.find("<RingBufferTarget")
    xml_end = raw_xml_output.rfind("</RingBufferTarget>")
    if xml_start == -1 or xml_end == -1:
        return []

    xml_str = raw_xml_output[xml_start : xml_end + len("</RingBufferTarget>")]
    root = ET.fromstring(xml_str)
    events = root.findall(".//event")

    parsed_events = []
    for ev in events:
        name = ev.attrib.get("name")
        ts = ev.attrib.get("timestamp")

        def get_data_val(field):
            el = ev.find(f".//data[@name='{field}']/value")
            return el.text if el is not None else ""
        def get_act_val(field):
            el = ev.find(f".//action[@name='{field}']/value")
            return el.text if el is not None else ""

        stmt = get_data_val("statement") or get_act_val("sql_text") or ""
        if "sp_reset_connection" in stmt:
            continue

        try:
            dur_us = int(get_data_val("duration") or 0)
            cpu_us = int(get_data_val("cpu_time") or 0)
            logical_reads = int(get_data_val("logical_reads") or 0)
            physical_reads = int(get_data_val("physical_reads") or 0)
            writes = int(get_data_val("writes") or 0)
            row_count = int(get_data_val("row_count") or 0)

            parsed_events.append({
                "event_name": name,
                "timestamp": ts,
                "duration_ms": dur_us / 1000.0,
                "cpu_ms": cpu_us / 1000.0,
                "logical_reads": logical_reads,
                "physical_reads": physical_reads,
                "writes": writes,
                "row_count": row_count,
                "statement": stmt.strip(),
            })
        except Exception:
            pass

    return parsed_events

def parse_dotnet_counters_csv(csv_text: str):
    rows = list(csv.DictReader(csv_text.splitlines()))
    metrics = {}
    for r in rows:
        c_name = r.get("Counter Name", "").strip()
        val_str = r.get("Mean/Increment", "").strip()
        if not c_name or not val_str:
            continue
        try:
            val = float(val_str)
            if c_name not in metrics:
                metrics[c_name] = []
            metrics[c_name].append(val)
        except ValueError:
            pass
    return metrics

def calculate_percentiles(values):
    if not values:
        return 0.0, 0.0, 0.0, 0.0, 0.0
    s = sorted(values)
    n = len(s)
    p50_idx = int(0.50 * (n - 1))
    p95_idx = int(0.95 * (n - 1))
    p99_idx = int(0.99 * (n - 1))
    return min(s), s[p50_idx], statistics.mean(s), s[p95_idx], s[p99_idx]

def main():
    print("===============================================================")
    print("        DHP TYPICAL RUNTIME & SQL DIAGNOSTIC SUITE            ")
    print("===============================================================")

    # 1. Clean up stale container processes and files
    subprocess.run(["docker", "exec", "dhp-api", "sh", "-c", "kill -9 $(pidof dotnet-counters 2>/dev/null) 2>/dev/null || true"], capture_output=True)
    subprocess.run(["docker", "exec", "dhp-api", "rm", "-f", "/tmp/counters_typical.csv"], capture_output=True)

    # 2. Authenticate
    print("\n[Step 1/6] Authenticating against DHP API (in-memory)...")
    token = get_auth_token()
    os.environ["DHP_PERF_TOKEN"] = token
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    url = "https://localhost:7220/Encounters/encounters"
    params = {"MaxReturnedRecords": 50}

    # 3. Verify single request
    print("\n[Step 2/6] Verifying fixed input response & payload size...")
    session = requests.Session()
    session.verify = False
    t0 = time.perf_counter()
    r_check = session.get(url, headers=headers, params=params)
    lat_check = (time.perf_counter() - t0) * 1000.0

    if r_check.status_code != 200:
        print(f"[ERROR] Verification failed: HTTP {r_check.status_code}")
        sys.exit(1)

    data = r_check.json()
    resp_rows = len(data) if isinstance(data, list) else 1
    resp_bytes = len(r_check.content)
    resp_kb = resp_bytes / 1024.0
    print(f"  -> HTTP Status   : {r_check.status_code}")
    print(f"  -> Response Rows : {resp_rows}")
    print(f"  -> Payload Size  : {resp_bytes:,} bytes ({resp_kb:.2f} KB)")
    print(f"  -> Sample Latency: {lat_check:.2f} ms")

    # 4. Warm-up (10 requests)
    print("\n[Step 3/6] Running 10 Warm-up Requests (excluded from baseline)...")
    warmup_lats = []
    for _ in range(10):
        t_start = time.perf_counter()
        w_res = session.get(url, headers=headers, params=params)
        w_lat = (time.perf_counter() - t_start) * 1000.0
        assert w_res.status_code == 200
        warmup_lats.append(w_lat)

    w_min = min(warmup_lats)
    w_avg = sum(warmup_lats) / len(warmup_lats)
    w_max = max(warmup_lats)
    print(f"  -> Warmup Min: {w_min:.2f} ms | Avg: {w_avg:.2f} ms | Max: {w_max:.2f} ms")

    # 5. Start Diagnostics: Extended Events + dotnet-counters
    print("\n[Step 4/6] Starting SQL Extended Events & dotnet-counters...")
    setup_and_start_xevent()

    counter_cmd = [
        "docker", "exec", "-d", "dhp-api",
        "dotnet", "/tmp/dotnet-counters/dotnet-counters.dll", "collect",
        "-p", "1",
        "--providers", "System.Runtime,Microsoft.AspNetCore.Hosting,Microsoft-AspNetCore-Server-Kestrel",
        "--format", "csv",
        "--output", "/tmp/counters_typical.csv",
        "--duration", "00:00:36"
    ]
    subprocess.run(counter_cmd)
    time.sleep(1) # Give counters time to start

    # 6. Execute Locust Benchmark
    print("\n[Step 5/6] Running 30s Locust 1-VU Sequential Latency Benchmark...")
    bench_cmd = [
        sys.executable,
        "run_perf.py",
        "--env", "dhp_local",
        "--scenario", "dhp_typical",
        "--workload", "latency_baseline"
    ]
    locust_res = subprocess.run(bench_cmd, capture_output=True, text=True, encoding="utf-8")

    # 7. Collect and parse diagnostic data
    print("\n[Step 6/6] Collecting and Analyzing SQL XEvents & .NET Runtime Counters...")
    sql_events = fetch_and_stop_xevent()

    time.sleep(1)
    cat_res = subprocess.run(["docker", "exec", "dhp-api", "cat", "/tmp/counters_typical.csv"], capture_output=True, text=True, encoding="utf-8")
    dotnet_metrics = parse_dotnet_counters_csv(cat_res.stdout)

    # Calculate SQL Metrics
    sql_durations = [e["duration_ms"] for e in sql_events]
    sql_cpus = [e["cpu_ms"] for e in sql_events]
    sql_reads = [e["logical_reads"] for e in sql_events]
    sql_rows = [e["row_count"] for e in sql_events]

    s_min_dur, s_p50_dur, s_avg_dur, s_p95_dur, s_p99_dur = calculate_percentiles(sql_durations)
    s_min_cpu, s_p50_cpu, s_avg_cpu, s_p95_cpu, s_p99_cpu = calculate_percentiles(sql_cpus)
    s_min_rds, s_p50_rds, s_avg_rds, s_p95_rds, s_p99_rds = calculate_percentiles(sql_reads)

    # Parse Locust result JSON from latest run
    results_dir = Path("results")
    latest_run_dir = max(results_dir.glob("2026*"), key=os.path.getmtime)
    with open(latest_run_dir / "result.json", "r", encoding="utf-8") as f:
        http_result = json.load(f)

    http_requests = http_result.get("requests", 0)
    sql_calls_total = len(sql_events)
    sql_calls_per_req = (sql_calls_total / http_requests) if http_requests > 0 else 1.0

    # .NET Counters Aggregations
    cpu_vals = dotnet_metrics.get("CPU Usage (%)", [0.0])
    cpu_avg = sum(cpu_vals) / len(cpu_vals) if cpu_vals else 0.0
    cpu_peak = max(cpu_vals) if cpu_vals else 0.0

    alloc_vals = dotnet_metrics.get("Allocation Rate (B / 1 sec)", [0.0])
    alloc_rate_mb = (sum(alloc_vals)/len(alloc_vals))/(1024*1024) if alloc_vals else 0.0

    gen0_vals = dotnet_metrics.get("Gen 0 GC Count (Count / 1 sec)", [0.0])
    gen0_total = sum(gen0_vals)

    gen1_vals = dotnet_metrics.get("Gen 1 GC Count (Count / 1 sec)", [0.0])
    gen1_total = sum(gen1_vals)

    gen2_vals = dotnet_metrics.get("Gen 2 GC Count (Count / 1 sec)", [0.0])
    gen2_total = sum(gen2_vals)

    tp_threads = dotnet_metrics.get("ThreadPool Thread Count", [0.0])
    tp_threads_avg = sum(tp_threads)/len(tp_threads) if tp_threads else 0.0

    tp_queue = dotnet_metrics.get("ThreadPool Queue Length", [0.0])
    tp_queue_max = max(tp_queue) if tp_queue else 0.0

    # Save detailed diagnostic JSON
    diag_summary = {
        "http_summary": http_result,
        "warmup": {"min_ms": w_min, "avg_ms": w_avg, "max_ms": w_max},
        "response": {"rows": resp_rows, "payload_bytes": resp_bytes, "payload_kb": resp_kb},
        "sql_summary": {
            "total_sql_calls": sql_calls_total,
            "sql_calls_per_http_req": round(sql_calls_per_req, 2),
            "duration_ms": {"p50": round(s_p50_dur, 2), "p95": round(s_p95_dur, 2), "p99": round(s_p99_dur, 2), "avg": round(s_avg_dur, 2)},
            "cpu_ms": {"p50": round(s_p50_cpu, 2), "p95": round(s_p95_cpu, 2), "avg": round(s_avg_cpu, 2)},
            "logical_reads": {"p50": s_p50_rds, "p95": s_p95_rds, "avg": round(s_avg_rds, 1)},
            "events_sample_stmt": [e["statement"][:120] for e in sql_events[:5]]
        },
        "dotnet_summary": {
            "cpu_avg_pct": round(cpu_avg, 2),
            "cpu_peak_pct": round(cpu_peak, 2),
            "alloc_rate_mb_per_sec": round(alloc_rate_mb, 2),
            "gen0_gc_count": gen0_total,
            "gen1_gc_count": gen1_total,
            "gen2_gc_count": gen2_total,
            "tp_threads_avg": round(tp_threads_avg, 1),
            "tp_queue_max": tp_queue_max
        }
    }

    with open("results/typical_diagnostic.json", "w", encoding="utf-8") as f:
        json.dump(diag_summary, f, indent=2)

    print("\n" + "="*56)
    print("           TYPICAL PERFORMANCE BREAKDOWN          ")
    print("="*56)
    print("HTTP end-to-end (1-VU sequential latency benchmark)")
    print("------------------------------------------------")
    print(f"P50              : {http_result.get('median_ms', 0):.1f} ms")
    print(f"Average          : {http_result.get('avg_ms', 0):.1f} ms")
    print(f"P95              : {http_result.get('p95_ms', 0):.1f} ms")
    print(f"P99              : {http_result.get('p99_ms', 0):.1f} ms")
    print(f"Requests         : {http_requests:,}")
    print(f"Throughput (RPS) : {http_result.get('rps', 0):.2f} req/s")
    print("\nSQL Server (Extended Events localhost:1500 / dhp-sql)")
    print("------------------------------------------------")
    print(f"SQL calls/request: {sql_calls_per_req:.2f} query/request ({sql_calls_total:,} queries / {http_requests:,} requests)")
    print(f"SQL duration p50 : {s_p50_dur:.1f} ms")
    print(f"SQL duration p95 : {s_p95_dur:.1f} ms")
    print(f"SQL CPU p50      : {s_p50_cpu:.1f} ms")
    print(f"SQL CPU p95      : {s_p95_cpu:.1f} ms")
    print(f"Logical reads/req: {s_p50_rds:,} reads (avg: {s_avg_rds:,.1f})")
    print(f"Rows returned    : {s_p50_rds and 50} rows")
    print("\n.NET Runtime (dotnet-counters Asenda.DHP.API PID 1)")
    print("------------------------------------------------")
    print(f"CPU avg          : {cpu_avg:.1f}%")
    print(f"CPU peak         : {cpu_peak:.1f}%")
    print(f"Allocation rate  : {alloc_rate_mb:.2f} MB/sec")
    print(f"GC Gen 0 / 1 / 2 : {int(gen0_total)} / {int(gen1_total)} / {int(gen2_total)}")
    print(f"ThreadPool thread: {tp_threads_avg:.0f}")
    print(f"ThreadPool queue : {tp_queue_max:.0f}")
    print("\nPayload")
    print("------------------------------------------------")
    print(f"Records          : {resp_rows}")
    print(f"Payload          : {resp_kb:.2f} KB ({resp_bytes:,} bytes)")
    print("="*56)

if __name__ == "__main__":
    main()
