"""
BaseService：所有 CRUD Service 的抽象基底
子類別只需傳入 table_id 與資料模型，即可繼承完整的 CRUD 操作
"""
from abc import ABC
from typing import TypeVar, Type
from pydantic import BaseModel
from ..core.nocodb_client import NocoDBClient

ModelT = TypeVar("ModelT", bound=BaseModel)


class BaseService(ABC):
    """
    封裝 NocoDB CRUD，讓各 Service 聚焦在業務邏輯
    """

    def __init__(self, client: NocoDBClient, table_id: str) -> None:
        self._client = client
        self._table_id = table_id

    async def list_all(self, limit: int = 100, offset: int = 0) -> dict:
        return await self._client.list_records(self._table_id, limit=limit, offset=offset)

    async def get_one(self, row_id: int) -> dict:
        return await self._client.get_record(self._table_id, row_id)

    async def create_one(self, model: BaseModel) -> dict:
        return await self._client.insert_one(self._table_id, model.model_dump(exclude_none=True))

    async def create_batch(self, models: list[BaseModel]) -> dict:
        records = [m.model_dump(exclude_none=True) for m in models]
        return await self._client.insert_bulk(self._table_id, records)

    async def update(self, row_id: int, data: dict) -> dict:
        return await self._client.update_record(self._table_id, row_id, data)

    async def delete(self, row_id: int) -> dict:
        return await self._client.delete_record(self._table_id, row_id)
