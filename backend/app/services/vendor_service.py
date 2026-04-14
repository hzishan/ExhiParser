from ..core.nocodb_client import NocoDBClient, noco_client
from ..core.config import settings
from ..models.vendor import VendorCreate, AIVendorRecord
from .base_service import BaseService


class VendorService(BaseService):
    """
    廠商業務邏輯層
    繼承 BaseService 的 CRUD，可在此加入廠商特有邏輯（如去重、格式驗證）
    """

    def __init__(self, client: NocoDBClient = noco_client) -> None:
        super().__init__(client, settings.nocodb_vendor_table_id)

    async def create_one(self, vendor: VendorCreate) -> dict:
        # 未來可在這裡加入：重複廠商名稱檢查、電話格式標準化…
        return await self._client.insert_one(
            self._table_id, vendor.model_dump(exclude_none=True)
        )

    async def create_batch(self, vendors: list[AIVendorRecord]) -> dict:
        records = [v.model_dump(exclude_none=True) for v in vendors]
        return await self._client.insert_bulk(self._table_id, records)

    async def search_by_service(self, keyword: str) -> dict:
        """依服務類型關鍵字搜尋"""
        where = f"(services,like,%{keyword}%)"
        return await self._client.list_records(self._table_id, where=where)

    async def search_by_names(self, names: list[str]) -> list[dict]:
        """依廠商名稱批次查詢（用於匯入前確認是否與現有資料重複）"""
        if not names:
            return []
        where = "~or".join(f"(vendor_name,eq,{n})" for n in names)
        result = await self._client.list_records(self._table_id, where=where, limit=500)
        return result.get("list", [])


# DI 用的工廠函式（FastAPI Depends）
def get_vendor_service() -> VendorService:
    return VendorService()
