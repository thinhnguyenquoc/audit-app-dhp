import csv
import os
from pathlib import Path
import re

CONTROLLERS_DIR = Path(r"D:\Source_Code\DHP_API\Asenda.DHP.API\Controllers")

def scan_controllers():
    results = []
    
    for file_path in sorted(CONTROLLERS_DIR.glob("*.cs")):
        if file_path.name in ["BaseApiController.cs", "ControllerExtensions.cs"]:
            continue
            
        content = file_path.read_text(encoding="utf-8", errors="replace")
        
        # Determine class name
        class_match = re.search(r'public\s+(?:partial\s+)?class\s+(\w+Controller)', content)
        if not class_match:
            continue
        controller_name = class_match.group(1)
        controller_base_route_name = controller_name[:-10] if controller_name.endswith("Controller") else controller_name
        
        # Check class level attributes
        class_header = content[:class_match.start()]
        
        # Controller route
        controller_route_match = re.search(r'\[Route\("([^"]+)"\)', class_header)
        controller_route = controller_route_match.group(1) if controller_route_match else "[controller]"
        controller_route = controller_route.replace("[controller]", controller_base_route_name)
        if not controller_route.startswith("/"):
            controller_route = "/" + controller_route

        # Class level auth
        class_has_authorize = "[Authorize" in class_header
        class_has_allow_anonymous = "[AllowAnonymous" in class_header

        # Find all public methods in class
        method_pattern = re.compile(
            r'((?:\[[^\]]+\]\s*)*)' # Attributes
            r'public\s+(?:async\s+)?(?:Task<ActionResult(?:<([^>]+)>)?>|Task<IActionResult>|ActionResult(?:<([^>]+)>)?|IActionResult|Task<([^>]+)>|Task|(\w+))\s+' # Return type
            r'(\w+)\s*\(([^)]*)\)', # Method name and params
            re.MULTILINE
        )
        
        for match in method_pattern.finditer(content[class_match.end():]):
            attrs = match.group(1)
            method_name = match.group(6)
            params = match.group(7).strip()
            
            if not attrs or "[NonAction" in attrs:
                continue
                
            # Determine HTTP method
            http_method = None
            action_route = ""
            for verb in ["HttpGet", "HttpPost", "HttpPut", "HttpDelete", "HttpPatch"]:
                if f"[{verb}" in attrs:
                    http_method = verb.replace("Http", "").upper()
                    m = re.search(rf'\[{verb}\((?:Template\s*=\s*)?"([^"]*)"\)', attrs)
                    if m:
                        action_route = m.group(1)
                    elif f"[{verb}]" in attrs or f"[{verb}()]" in attrs:
                        action_route = ""
                    break
            
            if not http_method:
                route_match = re.search(r'\[Route\("([^"]+)"\)', attrs)
                if route_match:
                    action_route = route_match.group(1)
                    http_method = "GET"
                else:
                    continue

            # Build full route
            if action_route.startswith("/"):
                full_route = action_route
            elif action_route:
                full_route = f"{controller_route}/{action_route}"
            else:
                full_route = controller_route
                
            full_route = re.sub(r'/+', '/', full_route)

            # Auth check: in ASP.NET Core, an endpoint requires auth only if Class or Method has [Authorize], AND method does not have [AllowAnonymous]
            if "[AllowAnonymous" in attrs:
                requires_auth = "No"
            elif "[Authorize" in attrs:
                requires_auth = "Yes"
            elif class_has_authorize and not class_has_allow_anonymous:
                requires_auth = "Yes"
            else:
                requires_auth = "No"

            # Parse Params
            body_param = "None"
            query_params = []
            if params:
                param_items = [p.strip() for p in params.split(",") if p.strip()]
                for p in param_items:
                    if "[FromBody" in p or "FromBody" in p:
                        body_param = p.split()[-1]
                    elif "[FromQuery" in p or "FromQuery" in p:
                        query_params.append(p.split()[-1])
                    elif "[FromRoute" in p or "FromRoute" in p:
                        pass
                    else:
                        if http_method in ["POST", "PUT", "PATCH"] and ("request" in p.lower() or "dto" in p.lower() or "model" in p.lower()):
                            body_param = p.split()[-1]
                        else:
                            query_params.append(p.split()[-1])

            query_param_str = ", ".join(query_params) if query_params else "None"

            # Read / Write classification
            if http_method == "GET":
                read_write = "SAFE READ"
            elif http_method == "POST":
                if any(w in method_name.lower() for w in ["search", "lookup", "filter", "query", "preview", "validate"]):
                    read_write = "READ_ONLY_POST"
                else:
                    read_write = "WRITE"
            else:
                read_write = "WRITE"

            # Complexity estimation
            complexity = "LOW"
            if "search" in method_name.lower() or "report" in method_name.lower() or "list" in method_name.lower() or "cqm" in controller_name.lower() or "ccda" in controller_name.lower():
                complexity = "HIGH" if ("report" in method_name.lower() or "cqm" in controller_name.lower() or "ccda" in controller_name.lower() or "export" in method_name.lower() or "analytics" in method_name.lower()) else "MEDIUM"
            elif "get" in method_name.lower() and ("byid" in method_name.lower() or "version" in method_name.lower() or "health" in method_name.lower() or "lookup" in method_name.lower() or "config" in method_name.lower()):
                complexity = "LOW"
            elif read_write == "WRITE":
                complexity = "MEDIUM"

            notes = f"Action: {method_name}"
            if "report" in method_name.lower() or "report" in controller_name.lower():
                notes += " | Potential heavy reporting query"

            results.append({
                "Controller": controller_name,
                "Action": method_name,
                "HTTP Method": http_method,
                "Route": full_route,
                "Requires Auth": requires_auth,
                "Request Body": body_param,
                "Query Params": query_param_str,
                "Read/Write": read_write,
                "Suspected Complexity": complexity,
                "Notes": notes
            })

    return results

if __name__ == "__main__":
    items = scan_controllers()
    output_file = Path(r"d:\audit-app-dhp\api-performance-test-kit-demo\performance-kit\api_inventory.csv")
    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "Controller", "Action", "HTTP Method", "Route", "Requires Auth",
            "Request Body", "Query Params", "Read/Write", "Suspected Complexity", "Notes"
        ])
        writer.writeheader()
        writer.writerows(items)
    print(f"Scanned {len(items)} endpoints across controllers. Saved to {output_file}")
