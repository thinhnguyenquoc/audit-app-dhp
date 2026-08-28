import os
import subprocess
import xml.etree.ElementTree as ET
import re

def main():
    pwd = os.environ.get("MSSQL_SA_PASSWORD")
    if not pwd:
        raise KeyError("MSSQL_SA_PASSWORD required")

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
    SET STATISTICS XML ON;

    DECLARE @__p_0 int = 50;
    SELECT TOP(@__p_0) [v].*
    FROM [vw_Encounters] AS [v]
    ORDER BY [v].[DOS] DESC, [v].[EncounterNum] DESC;
"@;

    $reader = $cmd.ExecuteReader();
    while ($reader.Read()) {{ }}
    $planXml = "";
    if ($reader.NextResult()) {{
        while ($reader.Read()) {{ $planXml = $reader.GetString(0) }}
    }}
    $reader.Close();
    $conn.Close();

    [System.IO.File]::WriteAllText("results/experiment_01/plan_after.xml", $planXml);
    $messages | Where-Object {{ $_ -like "Table *" }} | ForEach-Object {{ Write-Output $_ }}
    """

    res = subprocess.run(["pwsh", "-NoProfile", "-Command", ps_script], capture_output=True, text=True, encoding="utf-8")
    print("IO Messages:\n", res.stdout)

    # Parse plan XML
    content = Path("results/experiment_01/plan_after.xml").read_text(encoding="utf-8")
    clean_xml = re.sub(r'\sxmlns="[^"]+"', '', content, count=1)
    root = ET.fromstring(clean_xml)

    print("\n--- Operators Accessing Users Table in AFTER Plan ---")
    for op in root.findall(".//RelOp"):
        obj = op.find(".//Object")
        if obj is not None and "Users" in obj.attrib.get("Table", ""):
            node_id = op.attrib.get("NodeId")
            phy = op.attrib.get("PhysicalOp")
            alias = obj.attrib.get("Alias", "")
            index = obj.attrib.get("Index", "")
            runtime = op.find(".//RunTimeInformation/RunTimeCountersPerThread")
            act_rows = runtime.attrib.get("ActualRows", 0) if runtime is not None else 0
            act_reads = runtime.attrib.get("ActualRowsRead", 0) if runtime is not None and "ActualRowsRead" in runtime.attrib else 0
            act_execs = runtime.attrib.get("ActualExecutions", 0) if runtime is not None else 0
            print(f"Node #{node_id:<2} | {phy:<22} | Alias: {alias:<10} | Index: {index:<30} | ActRows: {act_rows:<6} | RowsRead: {act_reads:<6} | Executions: {act_execs}")

if __name__ == "__main__":
    main()
