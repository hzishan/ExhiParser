"""
NocoDB 0.3xx REST API 客戶端

0.3xx 版 data API 規格：
  GET    /api/v2/tables/{tableId}/records              list
  GET    /api/v2/tables/{tableId}/records/{rowId}      get one
  POST   /api/v2/tables/{tableId}/records              create  body = [{...}]  回傳 []
  PATCH  /api/v2/tables/{tableId}/records              update  body = [{"Id": n, ...fields}]
  DELETE /api/v2/tables/{tableId}/records              delete  body = [{"Id": n}]

注意：PATCH / DELETE 的 rowId 放在 body 而非 URL。
"""
import httpx
from .config import settings


class NocoDBClient:
    def __init__(self) -> None:
        self._base = settings.nocodb_base_url.rstrip("/")
        self._headers = {
            "xc-token": settings.nocodb_api_token,
            "Content-Type": "application/json",
        }

    def _url(self, table_id: str, suffix: str = "") -> str:
        return f"{self._base}/api/v2/tables/{table_id}/records{suffix}"

    def _raise(self, resp: httpx.Response) -> None:
        if not resp.is_success:
            raise httpx.HTTPStatusError(
                f"{resp.status_code} — NocoDB: {resp.text}",
                request=resp.request,
                response=resp,
            )

    # ── Read ──────────────────────────────────────────────

    async def list_records(
        self, table_id: str, where: str = "", limit: int = 100, offset: int = 0
    ) -> dict:
        params: dict = {"limit": limit, "offset": offset}
        if where:
            params["where"] = where
        async with httpx.AsyncClient() as c:
            resp = await c.get(self._url(table_id), headers=self._headers, params=params)
            self._raise(resp)
            return resp.json()

    async def get_record(self, table_id: str, row_id: int) -> dict:
        async with httpx.AsyncClient() as c:
            resp = await c.get(self._url(table_id, f"/{row_id}"), headers=self._headers)
            self._raise(resp)
            return resp.json()

    # ── Write ─────────────────────────────────────────────

    async def insert_one(self, table_id: str, data: dict) -> dict:
        payload = [{k: v for k, v in data.items() if k.lower() != "id"}]
        async with httpx.AsyncClient() as c:
            resp = await c.post(self._url(table_id), headers=self._headers, json=payload)
            self._raise(resp)
            # 0.3xx 版 bulk create 回傳 []，改從 list 取最後一筆確認
            result = resp.json()
            if isinstance(result, list) and len(result) > 0:
                return result[0]
            # 回傳空 list 時，撈最後一筆已建立的資料回傳
            latest = await self.list_records(table_id, limit=1, offset=0)
            records = latest.get("list", [])
            return records[0] if records else {"status": "created"}

    async def insert_bulk(self, table_id: str, records: list[dict]) -> dict:
        payload = [{k: v for k, v in r.items() if k.lower() != "id"} for r in records]
        async with httpx.AsyncClient() as c:
            resp = await c.post(self._url(table_id), headers=self._headers, json=payload)
            self._raise(resp)
            return {"inserted": len(payload), "response": resp.json()}

    async def update_record(self, table_id: str, row_id: int, data: dict) -> dict:
        # 0.3xx：rowId 放進 body array，不放 URL
        payload = [{"Id": row_id, **{k: v for k, v in data.items() if k.lower() != "id"}}]
        async with httpx.AsyncClient() as c:
            resp = await c.patch(self._url(table_id), headers=self._headers, json=payload)
            self._raise(resp)
            return resp.json()

    async def delete_record(self, table_id: str, row_id: int) -> dict:
        # 0.3xx：rowId 放進 body array，不放 URL
        async with httpx.AsyncClient() as c:
            resp = await c.request(
                "DELETE",
                self._url(table_id),
                headers=self._headers,
                json=[{"Id": row_id}],
            )
            self._raise(resp)
            return resp.json()


noco_client = NocoDBClient()
