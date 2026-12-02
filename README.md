---
glean_provenance: {"generation_id":"e36382004a7749ec9fab2709dbe77a95.1","generated_at":"2026-12-02T19:42:05Z","model":"Glean Assistant 570.180"}
---
# Cortex Cloud Multi-Tenant Asset Group Account Extractor

A Python-based utility to extract Cortex Cloud Asset Groups and determine associated Cloud Account IDs across multiple Cognizant Cortex tenants. The tool bypasses slow asset inventory queries by directly parsing asset group membership predicates, producing a consolidated CSV for cross-referencing with Prisma Cloud Account Groups.

## Overview

In large enterprise environments with millions of assets, querying individual asset records to determine account-group mapping is computationally expensive and prone to API timeouts. This utility queries the Cortex Asset Groups API (`/public_api/v1/asset-groups`) and extracts the cloud realm IDs directly from each group’s `membership_predicate` DSL structure.

## File Structure

* `cortex_asset_groups.py`: Main extraction script.
* `cortex-tenants.json`: Multi-tenant configuration file containing tenant credentials and endpoints.
* `cortex_asset_groups_cloud_accounts.csv`: Consolidated output file generated after script execution.

## Requirements

* Python 3.8 or higher
* `requests` library

Install dependencies using:

```bash
pip install requests
```

## Configuration

The script reads tenant definitions from `cortex-tenants.json` located in the working directory.

### Configuration Schema

Create or edit `cortex-tenants.json` with an array of tenant objects:

```json
[
  {
    "name": "Cognizant-Tenant-1",
    "fqdn": "api-tenant1.xdr.us.paloaltonetworks.com",
    "api_key": "YOUR_API_KEY_1",
    "api_key_id": "1"
  },
  {
    "name": "Cognizant-Tenant-2",
    "fqdn": "api-tenant2.xdr.us.paloaltonetworks.com",
    "api_key": "YOUR_API_KEY_2",
    "api_key_id": "1"
  }
]
```

### Parameter Reference

* `name`: Friendly identifier for the tenant. This value is stamped in each CSV row.
* `fqdn`: The Cortex tenant API domain (with or without `https://`).
* `api_key`: Cortex Cloud API key.
* `api_key_id`: Cortex Cloud API key identifier (`x-xdr-auth-id`).

### Custom Config Path

To point to a configuration file located in a different path, set the `CORTEX_TENANTS_FILE` environment variable:

```bash
export CORTEX_TENANTS_FILE="/path/to/cortex-tenants.json"
```

## Usage

Run the script from your terminal:

```bash
python3 cortex_asset_groups.py
```

### Execution Flow

1. The script loads and validates tenant definitions from `cortex-tenants.json`.
2. For each tenant, it paginates through `POST /public_api/v1/asset-groups` in batches of 100.
3. It inspects the `membership_predicate` field for each asset group, extracting unique AWS account numbers, Azure subscription IDs, or GCP project realms.
4. It aggregates results across all tenants and writes them to `cortex_asset_groups_cloud_accounts.csv`.

## Output Details

The output CSV file contains the following columns:

* `Tenant`: Name of the Cortex tenant instance.
* `Account Group ID`: Unique identifier of the asset group in Cortex.
* `Account Group Name`: Display name of the asset group.
* `Number of Accounts`: Total count of unique cloud accounts identified within the group predicate.
* `Sample Cloud Accounts`: Comma-separated preview of up to 10 identified cloud account IDs.

## Troubleshooting

* HTTP 401 / 403 Unauthorized: Ensure the API key has sufficient privileges to read Asset Groups, and verify the `api_key_id` matches the generated key in Cortex Cloud.
* Connection Timeouts: Verify network egress allows outbound HTTPS traffic on port 443 to Palo Alto Networks Cortex API endpoints.
* Non-Account Predicates: If an asset group filters on criteria other than cloud accounts (such as IP ranges or hostname tags), `Number of Accounts` will reflect 0 and the sample will indicate dynamic non-account predicate.

*Co-authored with AI from Glean · gen:e36382004a7749ec9fab2709dbe77a95.1 · 2026-12-02T19:42:05Z*