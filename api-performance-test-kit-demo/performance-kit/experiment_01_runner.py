import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
from performance_kit.auth_helper import get_auth_token

def run_sql(query: str, db: str = "dhp-local-autotest") -> str:
    pwd = os.environ.get("MSSQL_SA_PASSWORD")
    if not pwd:
        raise KeyError("MSSQL_SA_PASSWORD environment variable is required")
    
    cmd = [
        "docker", "exec",
        "-e", f"SQLCMDPASSWORD={pwd}",
        "dhp-sql",
        "/opt/mssql-tools18/bin/sqlcmd",
        "-S", "localhost",
        "-U", "sa",
        "-C",
        "-d", db,
        "-y", "0",
        "-Y", "0",
        "-Q", query
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise RuntimeError(f"SQL Error: {res.stderr}\n{res.stdout}")
    return res.stdout

def run_sql_with_io(query: str) -> dict:
    pwd = os.environ.get("MSSQL_SA_PASSWORD")
    if not pwd:
        raise KeyError("MSSQL_SA_PASSWORD environment variable is required")

    ps_script = f"""
    $connStr = "Server=127.0.0.1,1500;Database=dhp-local-autotest;User Id=sa;Password={pwd};Encrypt=false;TrustServerCertificate=true;";
    $conn = New-Object System.Data.SqlClient.SqlConnection($connStr);
    $conn.Open();
    $messages = [System.Collections.Generic.List[string]]::new();
    $conn.add_InfoMessage({{ param($sender, $e) $messages.Add($e.Message) }});

    $cmd = $conn.CreateCommand();
    $cmd.CommandText = @"
    SET NOCOUNT ON;
    SET STATISTICS IO ON;
    SET STATISTICS TIME ON;
    SET STATISTICS XML ON;

    {query}
"@;

    $reader = $cmd.ExecuteReader();
    $rows = 0;
    while ($reader.Read()) {{ $rows++ }}
    $planXml = "";
    if ($reader.NextResult()) {{
        while ($reader.Read()) {{ $planXml = $reader.GetString(0) }}
    }}
    $reader.Close();
    $conn.Close();

    $tableIO = @{{}};
    $totalReads = 0;
    $usersReads = 0;

    foreach ($msg in $messages) {{
        if ($msg -match "Table '([^']+)'.*?Scan count (\\d+).*?logical reads (\\d+)") {{
            $tbl = $matches[1];
            $reads = [int]$matches[3];
            $tableIO[$tbl] = $reads;
            $totalReads += $reads;
            if ($tbl -eq "Users") {{ $usersReads += $reads }}
        }}
    }}

    $outObj = @{{
        RowsReturned = $rows;
        TotalLogicalReads = $totalReads;
        UsersLogicalReads = $usersReads;
        TableIO = $tableIO;
        PlanXml = $planXml;
    }};

    $outObj | ConvertTo-Json -Depth 5 -Compress
    """

    res = subprocess.run(["pwsh", "-NoProfile", "-Command", ps_script], capture_output=True, text=True, encoding="utf-8")
    if res.returncode != 0:
        raise RuntimeError(f"PowerShell SQL Error: {res.stderr}")
    
    # Extract json from stdout
    stdout = res.stdout.strip()
    # In case there are warning lines, find JSON
    json_start = stdout.find("{")
    json_end = stdout.rfind("}")
    if json_start != -1 and json_end != -1:
        return json.loads(stdout[json_start : json_end + 1])
    return {"RowsReturned": 0, "TotalLogicalReads": 0, "UsersLogicalReads": 0, "TableIO": {}, "PlanXml": ""}

def compute_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def execute_locust_run(scenario: str = "dhp_typical", workload: str = "latency_baseline") -> dict:
    bench_cmd = [
        sys.executable,
        "run_perf.py",
        "--env", "dhp_local",
        "--scenario", scenario,
        "--workload", workload
    ]
    res = subprocess.run(bench_cmd, capture_output=True, text=True, encoding="utf-8")
    results_dir = Path("results")
    latest_run_dir = max(results_dir.glob("2026*"), key=os.path.getmtime)
    with open(latest_run_dir / "result.json", "r", encoding="utf-8") as f:
        return json.load(f)

def run_performance_battery(label: str, runs_count: int = 5) -> dict:
    print(f"\n>>> Running Performance Battery: {label} ({runs_count} runs of 30s 1-VU sequential)...")
    token = get_auth_token()
    os.environ["DHP_PERF_TOKEN"] = token
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    url = "https://localhost:7220/Encounters/encounters"
    params = {"MaxReturnedRecords": 50}

    session = requests.Session()
    session.verify = False

    # 1. Warm-up
    print(f"[{label}] Executing 10 warm-up requests...")
    for _ in range(10):
        r = session.get(url, headers=headers, params=params)
        assert r.status_code == 200

    # 2. Run 5 battery runs
    battery_results = []
    sql_exact_query = """
    DECLARE @__p_0 int = 50;
    SELECT TOP(@__p_0) [v].*
    FROM [vw_Encounters] AS [v]
    ORDER BY [v].[DOS] DESC, [v].[EncounterNum] DESC;
    """

    for i in range(1, runs_count + 1):
        print(f"[{label}] Run {i}/{runs_count} (30s)...")
        http_res = execute_locust_run()
        sql_io = run_sql_with_io(sql_exact_query)

        # Measure direct SQL execution time
        t0 = time.perf_counter()
        run_sql(sql_exact_query)
        sql_lat = (time.perf_counter() - t0) * 1000.0

        run_data = {
            "run": i,
            "http_p50": http_res.get("median_ms", 0),
            "http_avg": http_res.get("avg_ms", 0),
            "http_p95": http_res.get("p95_ms", 0),
            "http_p99": http_res.get("p99_ms", 0),
            "http_rps": http_res.get("rps", 0),
            "http_requests": http_res.get("requests", 0),
            "sql_duration_ms": sql_lat,
            "total_logical_reads": sql_io.get("TotalLogicalReads", 0),
            "users_logical_reads": sql_io.get("UsersLogicalReads", 0),
            "table_io": sql_io.get("TableIO", {}),
            "rows_returned": sql_io.get("RowsReturned", 0),
            "plan_xml": sql_io.get("PlanXml", "")
        }
        battery_results.append(run_data)
        print(f"       HTTP p95: {run_data['http_p95']:.1f}ms | SQL Latency: {run_data['sql_duration_ms']:.1f}ms | Total Reads: {run_data['total_logical_reads']:,} | Users Reads: {run_data['users_logical_reads']:,}")

    # Summary medians across runs
    p50_med = statistics.median([r["http_p50"] for r in battery_results])
    p95_med = statistics.median([r["http_p95"] for r in battery_results])
    p99_med = statistics.median([r["http_p99"] for r in battery_results])
    sql_med = statistics.median([r["sql_duration_ms"] for r in battery_results])
    reads_med = statistics.median([r["total_logical_reads"] for r in battery_results])
    users_reads_med = statistics.median([r["users_logical_reads"] for r in battery_results])

    return {
        "label": label,
        "runs": battery_results,
        "summary": {
            "http_p50_median": p50_med,
            "http_p95_median": p95_med,
            "http_p99_median": p99_med,
            "sql_duration_median": sql_med,
            "total_logical_reads_median": reads_med,
            "users_logical_reads_median": users_reads_med,
            "latest_plan_xml": battery_results[-1]["plan_xml"]
        }
    }

def main():
    out_dir = Path("results/experiment_01")
    out_dir.mkdir(parents=True, exist_ok=True)

    print("===============================================================")
    print("      EXPERIMENT 01: CSP JOIN VALIDATION & OPTIMIZATION       ")
    print("===============================================================")

    # -------------------------------------------------------------
    # PART 1: Preserve original state
    # -------------------------------------------------------------
    print("\n--- PART 1: Preserving Original State ---")
    orig_view_def = run_sql("SELECT OBJECT_DEFINITION(OBJECT_ID('dbo.vw_Encounters'));")
    orig_file = out_dir / "original_vw_Encounters.sql"
    orig_file.write_text(orig_view_def, encoding="utf-8")
    orig_sha = compute_sha256(orig_view_def)
    print(f"Original View Definition saved to {orig_file}")
    print(f"Original View SHA256: {orig_sha}")

    # -------------------------------------------------------------
    # PART 2: Semantic relationship audit
    # -------------------------------------------------------------
    print("\n--- PART 2: Semantic Relationship Audit ---")
    print("Auditing ProgressNotes & Users relationships in schema:")
    print("  - Table ProgressNotes columns:")
    pn_cols = run_sql("SELECT c.name, t.name AS type_name FROM sys.columns c JOIN sys.types t ON t.user_type_id = c.user_type_id WHERE c.object_id = OBJECT_ID('dbo.ProgressNotes') AND c.name LIKE '%Provider%' ORDER BY c.column_id;")
    print(pn_cols)

    # -------------------------------------------------------------
    # PART 3: Row counts & Duplication BEFORE fix
    # -------------------------------------------------------------
    print("\n--- PART 3: Checking Row Multiplication BEFORE Fix ---")
    cnt_before = run_sql("""
    SELECT 
        COUNT(*) AS TotalRows,
        COUNT(DISTINCT EncounterId) AS DistinctEncounterIds
    FROM dbo.vw_Encounters;
    """)
    print(cnt_before)

    dup_dist_before = run_sql("""
    WITH EncounterCounts AS (
        SELECT EncounterId, COUNT(*) AS RowMultiplier
        FROM dbo.vw_Encounters
        GROUP BY EncounterId
    )
    SELECT RowMultiplier, COUNT(*) AS EncounterCount
    FROM EncounterCounts
    GROUP BY RowMultiplier
    ORDER BY RowMultiplier;
    """)
    print("Duplicate distribution BEFORE fix:")
    print(dup_dist_before)

    # Check rows where PN.CoSignatureProviderId IS NOT NULL
    cosign_before = run_sql("""
    SELECT TOP 5
        E.Id AS EncounterId,
        PN.SignatureProviderId,
        PN.CoSignatureProviderId,
        SP.Id AS SP_Id,
        SP.FirstName AS SP_FirstName,
        CSP.Id AS CSP_Id,
        CSP.FirstName AS CSP_FirstName
    FROM dbo.Encounters AS E
    JOIN dbo.ProgressNotes AS PN ON PN.EncounterId = E.Id
    LEFT JOIN dbo.Users AS SP ON SP.Id = PN.SignatureProviderId
    LEFT JOIN dbo.Users AS CSP ON SP.Id = PN.CoSignatureProviderId
    WHERE PN.CoSignatureProviderId IS NOT NULL;
    """)
    print("Sample Co-Signed rows BEFORE fix (SP.Id = PN.CoSignatureProviderId):")
    print(cosign_before)

    # -------------------------------------------------------------
    # PART 4: Baseline Performance BEFORE fix (5 runs)
    # -------------------------------------------------------------
    print("\n--- PART 4: Baseline Performance Battery BEFORE Fix ---")
    perf_before = run_performance_battery("BEFORE_FIX", runs_count=5)
    with open(out_dir / "perf_before.json", "w", encoding="utf-8") as f:
        json.dump(perf_before, f, indent=2)

    # -------------------------------------------------------------
    # PART 5: Apply JOIN fix ONLY
    # -------------------------------------------------------------
    print("\n--- PART 5: Applying JOIN Fix on Local Test Database ---")
    fixed_view_def = orig_view_def.replace(
        "LEFT JOIN dbo.Users AS CSP\r\n                       ON SP.Id = PN.CoSignatureProviderId",
        "LEFT JOIN dbo.Users AS CSP\r\n                       ON CSP.Id = PN.CoSignatureProviderId"
    )
    if fixed_view_def == orig_view_def:
        # Try LF only
        fixed_view_def = orig_view_def.replace(
            "LEFT JOIN dbo.Users AS CSP\n                       ON SP.Id = PN.CoSignatureProviderId",
            "LEFT JOIN dbo.Users AS CSP\n                       ON CSP.Id = PN.CoSignatureProviderId"
        )
    if fixed_view_def == orig_view_def:
        # Regex replacement
        fixed_view_def = re.sub(
            r"(LEFT\s+JOIN\s+dbo\.Users\s+AS\s+CSP\s+ON\s+)SP\.Id(\s*=\s*PN\.CoSignatureProviderId)",
            r"\1CSP.Id\2",
            orig_view_def,
            flags=re.IGNORECASE
        )

    # Convert CREATE VIEW to ALTER VIEW for script execution
    alter_sql = re.sub(r"CREATE\s+VIEW", "ALTER VIEW", fixed_view_def, count=1, flags=re.IGNORECASE)
    run_sql(alter_sql)

    fixed_file = out_dir / "fixed_vw_Encounters.sql"
    fixed_file.write_text(fixed_view_def, encoding="utf-8")
    fixed_sha = compute_sha256(fixed_view_def)
    print(f"Fixed View Definition saved to {fixed_file}")
    print(f"Fixed View SHA256: {fixed_sha}")

    # -------------------------------------------------------------
    # PART 6: Correctness validation AFTER fix
    # -------------------------------------------------------------
    print("\n--- PART 6: Correctness Validation AFTER Fix ---")
    cnt_after = run_sql("""
    SELECT 
        COUNT(*) AS TotalRows,
        COUNT(DISTINCT EncounterId) AS DistinctEncounterIds
    FROM dbo.vw_Encounters;
    """)
    print(cnt_after)

    dup_dist_after = run_sql("""
    WITH EncounterCounts AS (
        SELECT EncounterId, COUNT(*) AS RowMultiplier
        FROM dbo.vw_Encounters
        GROUP BY EncounterId
    )
    SELECT RowMultiplier, COUNT(*) AS EncounterCount
    FROM EncounterCounts
    GROUP BY RowMultiplier
    ORDER BY RowMultiplier;
    """)
    print("Duplicate distribution AFTER fix:")
    print(dup_dist_after)

    cosign_after = run_sql("""
    SELECT TOP 5
        E.Id AS EncounterId,
        PN.SignatureProviderId,
        PN.CoSignatureProviderId,
        SP.Id AS SP_Id,
        SP.FirstName AS SP_FirstName,
        CSP.Id AS CSP_Id,
        CSP.FirstName AS CSP_FirstName
    FROM dbo.Encounters AS E
    JOIN dbo.ProgressNotes AS PN ON PN.EncounterId = E.Id
    LEFT JOIN dbo.Users AS SP ON SP.Id = PN.SignatureProviderId
    LEFT JOIN dbo.Users AS CSP ON CSP.Id = PN.CoSignatureProviderId
    WHERE PN.CoSignatureProviderId IS NOT NULL;
    """)
    print("Sample Co-Signed rows AFTER fix (CSP.Id = PN.CoSignatureProviderId):")
    print(cosign_after)

    # -------------------------------------------------------------
    # PART 7: Performance AFTER fix (5 runs)
    # -------------------------------------------------------------
    print("\n--- PART 7: Performance Battery AFTER Fix ---")
    perf_after = run_performance_battery("AFTER_FIX", runs_count=5)
    with open(out_dir / "perf_after.json", "w", encoding="utf-8") as f:
        json.dump(perf_after, f, indent=2)

    # -------------------------------------------------------------
    # PART 8 & 9: Summary Comparison & Plan Comparison
    # -------------------------------------------------------------
    b_sum = perf_before["summary"]
    a_sum = perf_after["summary"]

    def pct_chg(b, a):
        if b == 0: return "N/A"
        diff = a - b
        pct = (diff / b) * 100
        return f"{diff:+.1f} ({pct:+.1f}%)"

    print("\n" + "="*65)
    print("                    JOIN FIX EXPERIMENT RESULTS                  ")
    print("="*65)
    print(f"{'Metric':<25} | {'BEFORE':<12} | {'AFTER':<12} | {'CHANGE':<15}")
    print("-" * 65)
    print(f"{'HTTP p50 (ms)':<25} | {b_sum['http_p50_median']:<12.1f} | {a_sum['http_p50_median']:<12.1f} | {pct_chg(b_sum['http_p50_median'], a_sum['http_p50_median']):<15}")
    print(f"{'HTTP p95 (ms)':<25} | {b_sum['http_p95_median']:<12.1f} | {a_sum['http_p95_median']:<12.1f} | {pct_chg(b_sum['http_p95_median'], a_sum['http_p95_median']):<15}")
    print(f"{'HTTP p99 (ms)':<25} | {b_sum['http_p99_median']:<12.1f} | {a_sum['http_p99_median']:<12.1f} | {pct_chg(b_sum['http_p99_median'], a_sum['http_p99_median']):<15}")
    print(f"{'SQL duration (ms)':<25} | {b_sum['sql_duration_median']:<12.1f} | {a_sum['sql_duration_median']:<12.1f} | {pct_chg(b_sum['sql_duration_median'], a_sum['sql_duration_median']):<15}")
    print(f"{'Total Logical Reads':<25} | {int(b_sum['total_logical_reads_median']):<12,} | {int(a_sum['total_logical_reads_median']):<12,} | {pct_chg(b_sum['total_logical_reads_median'], a_sum['total_logical_reads_median']):<15}")
    print(f"{'Users Logical Reads':<25} | {int(b_sum['users_logical_reads_median']):<12,} | {int(a_sum['users_logical_reads_median']):<12,} | {pct_chg(b_sum['users_logical_reads_median'], a_sum['users_logical_reads_median']):<15}")
    print("="*65)

if __name__ == "__main__":
    main()
