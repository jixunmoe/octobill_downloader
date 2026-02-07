import argparse
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, AsyncGenerator

import httpx

VERIFY_SSL = os.environ.get("OCTOPUS_VERIFY_SSL", "true").lower() in ("true", "1")

@dataclass
class OctopusAccount:
    number: str
    balance: int
    accountType: str

    @property
    def balance_formatted(self) -> str:
        sign = "" if self.balance >= 0 else "-"
        return f"£{sign}{abs(self.balance) / 100:.2f}"

    def __str__(self) -> str:
        return f"<Account id={self.number},type={self.accountType}),balance={self.balance_formatted}>"


@dataclass
class OctopusBill:
    id: str
    billType: str

    fromDate: str = field(metadata={"description": "Start date of the billing period, yyyy-MM-dd"})
    toDate: str = field(metadata={"description": "End date of the billing period, yyyy-MM-dd"})
    temporaryUrl: str = field(metadata={"description": "S3 URL to download the bill PDF from, valid for a short time"})

    def __str__(self) -> str:
        return f"<Bill#{self.id} type={self.billType},range=({self.fromDate} to {self.toDate})>"

    @property
    def filename(self) -> str:
        return f'Octopus Bill #{self.id:0>9} ({self.billType}, {self.fromDate} to {self.toDate}).pdf'


class OctopusAPI:
    def __init__(self, bearer_token: str):
        self._graphql_url = "https://api.octopus.energy/v1/graphql/"
        self._bearer_token = bearer_token
        self.client = httpx.AsyncClient(verify=VERIFY_SSL)

        self.client.headers.update({
            "User-Agent": "Mozilla/5.0 (OctoBill Downloader)"
        })

    async def graphql(self, op: str, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        resp = await self.client.post(self._graphql_url, json={
            "operationName": op,
            "variables": variables or {},
            "query": query
        }, headers={
            "Authorization": self._bearer_token,
            "referer": "https://octopus.energy/",
            "Origin": "https://octopus.energy"
        })
        data = resp.json()
        if errors := data.get('errors'):
            raise RuntimeError(f"GraphQL error: {errors[0]['message']}")
        resp.raise_for_status()
        return data

    async def get_accounts(self) -> AsyncGenerator[OctopusAccount, None]:
        query = """
        query getLoggedInUserForBreadcrumbs {
            viewer {
                id
                accounts {
                    number
                    balance
                    accountType
                }
            }
        }
        """
        resp = await self.graphql("getLoggedInUserForBreadcrumbs", query)
        data = resp.get('data', {}).get('viewer', None)

        for account_data in data.get('accounts', []):
            yield OctopusAccount(**account_data)

    async def get_bills(self, account_number: str, cursor: str | None = None) -> AsyncGenerator[OctopusBill, None]:
        query = """
query getBills($accountNumber: String!, $cursor: String) {
  account(accountNumber: $accountNumber) {
    accountType
    bills(first: 12, after: $cursor) {
      edges {
        cursor
        node {
          id
          billType
          fromDate
          toDate
          temporaryUrl
        }
      }
      pageInfo {
        endCursor
        hasNextPage
      }
    }
  }
}
        """.strip()

        while True:
            resp = await self.graphql("getBills", query, variables={"accountNumber": account_number, "cursor": cursor})
            bills_obj = resp.get('data', {}).get('account', {}).get('bills', {})
            bills_list_dict = bills_obj.get('edges', [])
            bills_page_info = bills_obj.get('pageInfo', {})

            for bill_dict in bills_list_dict:
                yield OctopusBill(**bill_dict.get('node'))

            if not bills_page_info.get('hasNextPage', False):
                break
            cursor = bills_page_info.get('endCursor', None)
            if not cursor:
                raise ValueError("No cursor returned, but hasNextPage is True.")

    async def aclose(self):
        await self.client.aclose()


async def download_bills(token: str, output_dir: os.PathLike[str]) -> int:
    api = OctopusAPI(token)

    error_count = 0
    async for account in api.get_accounts():
        print(f"Found account: {account}")
        async for bill in api.get_bills(account.number):
            print(f"  Found bill: {bill}")
            bill_path = Path(output_dir) / bill.filename
            print(f"    Download -> {bill_path}", end="", flush=True)
            try:
                with open(bill_path, "wb") as f:
                    async with api.client.stream("GET", bill.temporaryUrl) as resp:
                        resp.raise_for_status()
                        async for chunk in resp.aiter_bytes():
                            f.write(chunk)
                            print(".", end="", flush=True)
                print("OK")
            except Exception as e:
                print(f"FAILED: {e!r}")
                error_count += 1
                continue
    await api.aclose()
    return error_count


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-O", "--output-dir", default="bills", help="Directory to save downloaded bills to")
    parser.add_argument("-t", "--token", default="", help="Bearer token to use for authentication")
    args = parser.parse_args()

    # args
    bearer_token = args.token or os.environ.get("OCTOPUS_BEARER_TOKEN", "")
    output_dir = Path(args.output_dir)
    output_dir.mkdir(exist_ok=True, parents=True)
    if not bearer_token:
        print("OCTOPUS_BEARER_TOKEN environment variable not set.", file=sys.stderr)
        return 1

    return await download_bills(bearer_token, output_dir)


# Press the green button in the gutter to run the script.
if __name__ == '__main__':
    import asyncio

    rc = asyncio.run(main())
    sys.exit(rc)
