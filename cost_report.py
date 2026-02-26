import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
from typing import Tuple

import pandas as pd
from azure.identity import DefaultAzureCredential
from azure.mgmt.costmanagement import CostManagementClient

DEFAULT_FROM = "20260219"
DATE_FMT = "%Y%m%d"
SUB_ID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def parse_dates(from_str: str | None, to_str: str | None) -> Tuple[dt.date, dt.date]:
    if from_str is None:
        from_str = DEFAULT_FROM
    try:
        from_date = dt.datetime.strptime(from_str, DATE_FMT).date()
    except ValueError as exc:
        raise SystemExit(f"Invalid --from date: {from_str}. Expected YYYYMMDD.") from exc

    if to_str is None:
        to_date = dt.date.today()
    else:
        try:
            to_date = dt.datetime.strptime(to_str, DATE_FMT).date()
        except ValueError as exc:
            raise SystemExit(f"Invalid --to date: {to_str}. Expected YYYYMMDD.") from exc

    if from_date > to_date:
        raise SystemExit("--from date must be on or before --to date.")

    return from_date, to_date


def build_query(from_date: dt.date, to_date: dt.date) -> dict:
    # Azure Cost Management expects ISO-8601 datetime strings.
    from_iso = dt.datetime.combine(from_date, dt.time.min).strftime("%Y-%m-%dT%H:%M:%SZ")
    to_iso = dt.datetime.combine(to_date, dt.time.max).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "type": "ActualCost",
        "timeframe": "Custom",
        "time_period": {
            "from": from_iso,
            "to": to_iso,
        },
        "dataset": {
            "granularity": "Daily",
            "aggregation": {
                "totalCost": {
                    "name": "PreTaxCost",
                    "function": "Sum",
                }
            },
            "grouping": [
                {"type": "Dimension", "name": "ResourceGroupName"},
                {"type": "Dimension", "name": "ResourceId"},
                {"type": "Dimension", "name": "ServiceName"},
                {"type": "Dimension", "name": "Meter"},
            ],
        },
    }


def resolve_subscription_id(subscription_input: str) -> str:
    if SUB_ID_RE.match(subscription_input):
        return subscription_input

    # Resolve by subscription name via Azure CLI.
    try:
        az_path = shutil.which("az") or shutil.which("az.cmd")
        if not az_path:
            raise FileNotFoundError("az not found in PATH")
        result = subprocess.run(
            [
                az_path,
                "account",
                "list",
                "--query",
                "[].{id:id,name:name}",
                "-o",
                "json",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise SystemExit(
            "Azure CLI가 필요합니다. 구독 이름으로 조회하려면 'az'가 PATH에 있어야 합니다."
        ) from exc
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"Azure CLI 호출 실패: {exc.stderr.strip()}") from exc

    try:
        accounts = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit("Azure CLI 응답을 파싱할 수 없습니다.") from exc

    matches = [a for a in accounts if a.get("name") == subscription_input]
    if not matches:
        raise SystemExit(
            f"구독 이름을 찾을 수 없습니다: {subscription_input}. "
            "az account list 로 이름을 확인하세요."
        )
    if len(matches) > 1:
        raise SystemExit(
            f"구독 이름이 중복됩니다: {subscription_input}. "
            "구독 ID를 사용하세요."
        )

    return matches[0]["id"]


def run_report(subscription_id: str | None, subscription_name: str | None, resource_group: str, from_date: dt.date, to_date: dt.date) -> pd.DataFrame:
    credential = DefaultAzureCredential(exclude_interactive_browser_credential=False)
    client = CostManagementClient(credential)

    if subscription_id:
        resolved_sub_id = resolve_subscription_id(subscription_id)
    else:
        resolved_sub_id = resolve_subscription_id(subscription_name or "")
    scope = f"/subscriptions/{resolved_sub_id}/resourceGroups/{resource_group}"
    query = build_query(from_date, to_date)

    result = client.query.usage(scope=scope, parameters=query)
    columns = [c.name for c in result.columns]
    rows = result.rows or []

    df = pd.DataFrame(rows, columns=columns)

    # ResourceName is not a valid grouping dimension; derive it from ResourceId.
    if "ResourceId" in df.columns:
        df["ResourceName"] = df["ResourceId"].astype(str).str.rstrip("/").str.split("/").str[-1]

    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Azure Cost report for a specific Resource Group.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--subscription-id", help="Azure subscription ID (GUID)")
    group.add_argument("--subscription-name", help="Azure subscription name")
    parser.add_argument("--resource-group", required=True, help="Azure resource group name")
    parser.add_argument("--from", dest="from_date", help="Start date (YYYYMMDD). Default: 20260219")
    parser.add_argument("--to", dest="to_date", help="End date (YYYYMMDD). Default: today")
    parser.add_argument("--output-dir", default="output", help="Output directory (default: output)")

    args = parser.parse_args()
    from_date, to_date = parse_dates(args.from_date, args.to_date)

    df = run_report(args.subscription_id, args.subscription_name, args.resource_group, from_date, to_date)

    os.makedirs(args.output_dir, exist_ok=True)
    from_tag = from_date.strftime(DATE_FMT)
    to_tag = to_date.strftime(DATE_FMT)

    csv_path = os.path.join(args.output_dir, f"cost_report_{from_tag}_{to_tag}.csv")
    xlsx_path = os.path.join(args.output_dir, f"cost_report_{from_tag}_{to_tag}.xlsx")

    df.to_csv(csv_path, index=False)
    df.to_excel(xlsx_path, index=False)

    print(f"Wrote {csv_path}")
    print(f"Wrote {xlsx_path}")


if __name__ == "__main__":
    main()
