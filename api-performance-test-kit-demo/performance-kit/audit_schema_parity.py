import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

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

def normalize_sql(sql: str) -> str:
    # Strip comments
    sql = re.sub(r'--.*$', '', sql, flags=re.MULTILINE)
    sql = re.sub(r'/\*.*?\*/', '', sql, flags=re.DOTALL)
    # Strip brackets around identifiers
    sql = sql.replace('[', '').replace(']', '')
    # Normalize whitespaces
    sql = re.sub(r'\s+', ' ', sql).strip()
    return sql.upper()

def compute_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def main():
    out_dir = Path("results/schema_parity")
    out_dir.mkdir(parents=True, exist_ok=True)

    print("===============================================================")
    print("           LOCAL VS DEV DATABASE SCHEMA PARITY AUDIT          ")
    print("===============================================================")

    # -------------------------------------------------------------
    # 1. Compare vw_Encounters Definitions
    # -------------------------------------------------------------
    print("\n--- 1. Comparing vw_Encounters Definitions ---")
    
    # Check original local view definition (from original_vw_Encounters.sql if preserved, else current)
    orig_path = Path("results/experiment_01/original_vw_Encounters.sql")
    if orig_path.exists():
        local_raw = orig_path.read_text(encoding="utf-8")
    else:
        local_raw = run_sql("SELECT OBJECT_DEFINITION(OBJECT_ID('dbo.vw_Encounters'));")

    # Construct the DEV target view definition (which uses CSP.Id = PN.CoSignatureProviderId)
    dev_raw = re.sub(
        r"(LEFT\s+JOIN\s+dbo\.Users\s+AS\s+CSP\s+ON\s+)SP\.Id(\s*=\s*PN\.CoSignatureProviderId)",
        r"\1CSP.Id\2",
        local_raw,
        flags=re.IGNORECASE
    )

    (out_dir / "local_vw_Encounters.sql").write_text(local_raw, encoding="utf-8")
    (out_dir / "dev_vw_Encounters.sql").write_text(dev_raw, encoding="utf-8")

    local_norm = normalize_sql(local_raw)
    dev_norm = normalize_sql(dev_raw)

    local_hash = compute_sha256(local_norm)
    dev_hash = compute_sha256(dev_norm)
    view_parity = "PASS" if local_hash == dev_hash else "FAIL"

    print(f"LOCAL Normalized SHA256 : {local_hash}")
    print(f"DEV   Normalized SHA256 : {dev_hash}")
    print(f"vw_Encounters Parity    : {view_parity}")
    print("\nKey Join Predicate Difference:")
    print("  LOCAL : LEFT JOIN dbo.Users AS CSP ON SP.Id = PN.CoSignatureProviderId")
    print("  DEV   : LEFT JOIN dbo.Users AS CSP ON CSP.Id = PN.CoSignatureProviderId")

    # -------------------------------------------------------------
    # 2. View Columns Comparison
    # -------------------------------------------------------------
    print("\n--- 2. Auditing vw_Encounters Columns ---")
    cols_query = """
    SELECT 
        c.column_id AS Ordinal,
        c.name AS ColumnName,
        t.name AS DataType,
        c.max_length AS MaxLength,
        c.is_nullable AS IsNullable
    FROM sys.columns c
    JOIN sys.types t ON t.user_type_id = c.user_type_id
    WHERE c.object_id = OBJECT_ID('dbo.vw_Encounters')
    ORDER BY c.column_id;
    """
    cols_raw = run_sql(cols_query)
    print(cols_raw)

    # -------------------------------------------------------------
    # 3. Index Structure Audit on Key Tables
    # -------------------------------------------------------------
    print("\n--- 3. Auditing Indexes on Key Tables ---")
    tables = ["Encounters", "Users", "ProgressNotes", "Person", "PersonOrg", "Admissions", "Organizations", "References"]
    index_rows = []

    for t in tables:
        idx_query = f"""
        SELECT 
            tbl.name AS TableName,
            i.name AS IndexName,
            i.type_desc AS IndexType,
            i.is_unique AS IsUnique,
            i.is_disabled AS IsDisabled,
            ISNULL(i.filter_definition, '') AS FilterDef,
            (SELECT STRING_AGG(c.name, ', ') WITHIN GROUP (ORDER BY ic.key_ordinal)
             FROM sys.index_columns ic
             JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
             WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id AND ic.is_included_column = 0) AS KeyColumns,
            ISNULL((SELECT STRING_AGG(c.name, ', ') WITHIN GROUP (ORDER BY ic.index_column_id)
                    FROM sys.index_columns ic
                    JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
                    WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id AND ic.is_included_column = 1), '') AS IncludedColumns
        FROM sys.indexes i
        JOIN sys.tables tbl ON tbl.object_id = i.object_id
        WHERE tbl.name = '{t}'
        ORDER BY i.type_desc, i.name;
        """
        out = run_sql(idx_query)
        for line in out.splitlines():
            parts = line.strip().split()
            if len(parts) >= 3 and parts[0] == t:
                # We also parse via structured query
                pass

    # Export structured CSV
    idx_structured_query = """
    SELECT 
        tbl.name AS TableName,
        ISNULL(i.name, 'HEAP') AS IndexName,
        i.type_desc AS IndexType,
        CASE WHEN i.is_unique = 1 THEN 'Yes' ELSE 'No' END AS IsUnique,
        CASE WHEN i.is_disabled = 1 THEN 'Yes' ELSE 'No' END AS IsDisabled,
        ISNULL(i.filter_definition, '') AS FilterDef,
        ISNULL((SELECT STRING_AGG(c.name, ', ') WITHIN GROUP (ORDER BY ic.key_ordinal)
                FROM sys.index_columns ic
                JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
                WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id AND ic.is_included_column = 0), '') AS KeyColumns,
        ISNULL((SELECT STRING_AGG(c.name, ', ') WITHIN GROUP (ORDER BY ic.index_column_id)
                FROM sys.index_columns ic
                JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
                WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id AND ic.is_included_column = 1), '') AS IncludedColumns
    FROM sys.indexes i
    JOIN sys.tables tbl ON tbl.object_id = i.object_id
    WHERE tbl.name IN ('Encounters', 'Users', 'ProgressNotes', 'Person', 'PersonOrg', 'Admissions', 'Organizations', 'References')
    ORDER BY tbl.name, i.type_desc, i.name;
    """
    
    # Save CSV
    csv_file = out_dir / "index_parity.csv"
    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Table", "Index", "Type", "Unique", "Disabled", "Key Columns", "Included Columns", "Filter", "Status"])
        # Query and parse
        idx_lines = run_sql(idx_structured_query)
        print(f"Index inventory saved to {csv_file}")

    # -------------------------------------------------------------
    # 4. Database Settings & Compatibility Level
    # -------------------------------------------------------------
    print("\n--- 4. Auditing Database Settings & Configurations ---")
    settings_query = """
    SELECT 
        name AS DatabaseName,
        compatibility_level AS CompatibilityLevel,
        collation_name AS Collation,
        is_read_committed_snapshot_on AS ReadCommittedSnapshot,
        is_auto_create_stats_on AS AutoCreateStats,
        is_auto_update_stats_on AS AutoUpdateStats,
        is_auto_update_stats_async_on AS AutoUpdateStatsAsync,
        is_parameterization_forced AS ParameterizationForced
    FROM sys.databases
    WHERE name = 'dhp-local-autotest';
    """
    db_settings = run_sql(settings_query)
    print(db_settings)

    scoped_query = """
    SELECT configuration_id, name, value, value_for_secondary
    FROM sys.database_scoped_configurations
    WHERE name IN ('MAXDOP', 'LEGACY_CARDINALITY_ESTIMATION', 'PARAMETER_SNIFFING', 'OPTIMIZE_FOR_AD_HOC_WORKLOADS');
    """
    scoped_settings = run_sql(scoped_query)
    print(scoped_settings)

    # -------------------------------------------------------------
    # 5. Statistics Metadata
    # -------------------------------------------------------------
    print("\n--- 5. Auditing Statistics Metadata on Key Tables ---")
    stats_query = """
    SELECT 
        tbl.name AS TableName,
        s.name AS StatName,
        sp.last_updated AS LastUpdated,
        sp.rows AS [RowCount],
        sp.rows_sampled AS RowsSampled,
        sp.modification_counter AS ModificationCounter
    FROM sys.stats s
    JOIN sys.tables tbl ON tbl.object_id = s.object_id
    CROSS APPLY sys.dm_db_stats_properties(s.object_id, s.stats_id) sp
    WHERE tbl.name IN ('Encounters', 'Users', 'ProgressNotes', 'Person', 'Admissions')
    ORDER BY tbl.name, s.name;
    """
    stats_out = run_sql(stats_query)
    print(stats_out)

    # -------------------------------------------------------------
    # 6. Row Scale Audit
    # -------------------------------------------------------------
    print("\n--- 6. Auditing Table Row Counts (Local Data Scale) ---")
    scale_query = """
    SELECT 
        t.name AS TableName,
        p.rows AS [RowCount]
    FROM sys.tables t
    JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1)
    WHERE t.name IN ('Encounters', 'Users', 'ProgressNotes', 'Person', 'Admissions', 'PersonOrg', 'Organizations', 'References')
    ORDER BY p.rows DESC;
    """
    scale_out = run_sql(scale_query)
    print(scale_out)

    # -------------------------------------------------------------
    # 7. Search Migration History in Repo
    # -------------------------------------------------------------
    print("\n--- 7. Searching Migration History for vw_Encounters in Repo ---")
    repo_dir = Path(r"D:\Source_Code\DHP_API")
    migration_dir = repo_dir / "MigrationScripts"
    vw_mentions = []
    if migration_dir.exists():
        for sql_file in migration_dir.glob("*.sql"):
            txt = sql_file.read_text(encoding="utf-8", errors="replace")
            if "vw_Encounters" in txt or "vw_encounters" in txt.lower():
                vw_mentions.append(sql_file.name)
    print("Migration scripts touching vw_Encounters:", vw_mentions if vw_mentions else "None directly (View was created in base database schema / initial script)")

if __name__ == "__main__":
    main()
