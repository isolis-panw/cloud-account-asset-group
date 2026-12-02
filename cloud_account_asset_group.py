import os
import json
import csv
import re
import requests
from typing import List, Dict, Any, Set

CONFIG_FILE = os.getenv("CORTEX_TENANTS_FILE", "cortex-tenants.json")
OUTPUT_CSV = "cortex_asset_groups_cloud_accounts.csv"

def load_tenants_from_file(config_path: str = CONFIG_FILE) -> List[Dict[str, str]]:
    """
    Loads and validates tenant configurations from cortex-tenants.json.
    """
    if not os.path.exists(config_path):
        raise FileNotFoundError(
            f"Configuration file '{config_path}' not found. "
            "Please ensure cortex-tenants.json exists in the current directory or set CORTEX_TENANTS_FILE."
        )

    with open(config_path, "r", encoding="utf-8") as f:
        try:
            tenants = json.load(f)
        except json.JSONDecodeError as err:
            raise ValueError(f"Invalid JSON in '{config_path}': {err}")

    if not isinstance(tenants, list):
        raise ValueError(f"Root structure in '{config_path}' must be a JSON array of tenant objects.")

    validated_tenants = []
    for idx, t in enumerate(tenants):
        name = t.get("name", f"Tenant-{idx+1}")
        fqdn = t.get("fqdn")
        api_key = t.get("api_key")
        api_key_id = str(t.get("api_key_id", "1"))

        if not fqdn or not api_key:
            print(f"[!] Warning: Skipping entry #{idx+1} ({name}) - missing 'fqdn' or 'api_key'.")
            continue

        validated_tenants.append({
            "name": name,
            "fqdn": fqdn,
            "api_key": api_key,
            "api_key_id": api_key_id
        })

    if not validated_tenants:
        raise ValueError(f"No valid tenant configurations found in '{config_path}'.")

    return validated_tenants

def extract_realms_from_predicate(predicate_data: Any) -> Set[str]:
    """
    Recursively inspects the membership_predicate JSON structure to extract
    cloud account IDs / realms (e.g., AWS 12-digit IDs, Azure subscriptions, GCP projects).
    Falls back to regex pattern extraction if predicate is stored as a raw query string.
    """
    realms: Set[str] = set()

    if not predicate_data:
        return realms

    if isinstance(predicate_data, str):
        try:
            parsed = json.loads(predicate_data)
            return extract_realms_from_predicate(parsed)
        except (json.JSONDecodeError, TypeError):
            aws_matches = re.findall(r'\b\d{12}\b', predicate_data)
            realms.update(aws_matches)
            return realms

    if isinstance(predicate_data, dict):
        field_name = str(predicate_data.get("field", "")).lower()
        if any(key in field_name for key in ["realm", "account", "cloud_provider_account"]):
            val = predicate_data.get("value")
            if isinstance(val, list):
                realms.update(str(v).strip() for v in val if v)
            elif val is not None:
                realms.add(str(val).strip())

        for key, value in predicate_data.items():
            if isinstance(value, (dict, list)):
                realms.update(extract_realms_from_predicate(value))

    elif isinstance(predicate_data, list):
        for item in predicate_data:
            realms.update(extract_realms_from_predicate(item))

    return realms

def fetch_tenant_asset_groups(tenant: Dict[str, str]) -> List[Dict[str, Any]]:
    """
    Paginates through /public_api/v1/asset-groups for a single Cortex Cloud tenant.
    """
    tenant_name = tenant["name"]
    fqdn = tenant["fqdn"].replace("https://", "").strip("/")
    api_key = tenant["api_key"]
    api_key_id = tenant["api_key_id"]

    endpoint = f"https://{fqdn}/public_api/v1/asset-groups"
    headers = {
        "x-xdr-auth-id": api_key_id,
        "Authorization": api_key,
        "Content-Type": "application/json"
    }

    results = []
    page_size = 100
    search_from = 0

    print(f"\n[+] Querying tenant '{tenant_name}' ({fqdn})...")

    while True:
        payload = {
            "request_data": {
                "search_from": search_from,
                "search_to": search_from + page_size,
                "sort": {
                    "field": "name",
                    "keyword": "asc"
                }
            }
        }

        try:
            resp = requests.post(endpoint, headers=headers, json=payload, timeout=45)
            resp.raise_for_status()
            data = resp.json().get("reply", {})
        except requests.exceptions.RequestException as e:
            print(f"    [!] Error requesting asset groups for {tenant_name}: {e}")
            break

        groups = (
            data.get("asset_groups")
            or data.get("data")
            or data.get("rows")
            or []
        )

        if not groups:
            break

        for group in groups:
            group_id = (
                group.get("XDM.ASSET_GROUP.ID")
                or group.get("group_id")
                or group.get("id")
                or ""
            )
            group_name = (
                group.get("XDM.ASSET_GROUP.NAME")
                or group.get("group_name")
                or group.get("name")
                or ""
            )
            predicate = (
                group.get("membership_predicate")
                or group.get("XDM.ASSET_GROUP.MEMBERSHIP_PREDICATE")
                or group.get("predicate")
                or ""
            )

            realms = sorted(extract_realms_from_predicate(predicate))

            results.append({
                "Tenant": tenant_name,
                "Account Group ID": group_id,
                "Account Group Name": group_name,
                "Number of Accounts": len(realms),
                "Sample Cloud Accounts": ", ".join(realms[:10]) if realms else "None (Dynamic / Non-Account Predicate)"
            })

        total_count = data.get("total_count", 0)
        search_from += len(groups)
        print(f"    Fetched {len(groups)} groups (Progress: {search_from}/{total_count if total_count else '?'})")

        if len(groups) < page_size or (total_count and search_from >= total_count):
            break

    return results

def main():
    tenants = load_tenants_from_file()
    print(f"Loaded configuration for {len(tenants)} tenant(s) from '{CONFIG_FILE}'.")

    all_rows = []
    for tenant in tenants:
        rows = fetch_tenant_asset_groups(tenant)
        all_rows.extend(rows)

    fieldnames = [
        "Tenant",
        "Account Group ID",
        "Account Group Name",
        "Number of Accounts",
        "Sample Cloud Accounts"
    ]

    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"\n[✓] Successfully processed {len(all_rows)} total asset group records across {len(tenants)} tenant(s).")
    print(f"[✓] Output written to {OUTPUT_CSV}")

if __name__ == "__main__":
    main()
