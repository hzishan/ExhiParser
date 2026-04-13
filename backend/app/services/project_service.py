from ..core.nocodb_client import NocoDBClient, noco_client
from ..core.config import settings
from ..models.project import ProjectCreate
from .base_service import BaseService


class ProjectService(BaseService):
    def __init__(self, client: NocoDBClient = noco_client) -> None:
        super().__init__(client, settings.nocodb_project_table_id)

    async def create_one(self, project: ProjectCreate) -> dict:
        return await self._client.insert_one(
            self._table_id, project.model_dump(exclude_none=True)
        )

    async def create_batch(self, projects: list[ProjectCreate]) -> dict:
        records = [p.model_dump(exclude_none=True) for p in projects]
        return await self._client.insert_bulk(self._table_id, records)

    async def filter_by_status(self, status: str) -> dict:
        where = f"(status,eq,{status})"
        return await self._client.list_records(self._table_id, where=where)


def get_project_service() -> ProjectService:
    return ProjectService()
