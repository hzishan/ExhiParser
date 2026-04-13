from pydantic import BaseModel
from typing import Optional


class ProjectBase(BaseModel):
    project_name: str
    project_manager: Optional[str] = None
    account_manager: Optional[str] = None   # 需在 NocoDB 手動新增此欄位（Text）
    tech_tags: Optional[str] = None         # 逗號分隔，如 "LLM, YOLO, React"
    description: Optional[str] = None
    status: Optional[str] = "規劃中"        # 規劃中 / 進行中 / 完成 / 暫停
    buget: Optional[str] = None             # NocoDB 欄位原名（拼字錯誤保留）
    period: Optional[str] = None            # 如 "2026-Q2" 或 "2026-04~2026-09"


class ProjectCreate(ProjectBase):
    pass


class ProjectResponse(ProjectBase):
    Id: int

    class Config:
        populate_by_name = True


class AIProjectRecord(BaseModel):
    """AI 解析出的專案資料 — 所有欄位皆可為空，不做強制驗證"""
    project_name: Optional[str] = None
    project_manager: Optional[str] = None
    account_manager: Optional[str] = None
    tech_tags: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    buget: Optional[str] = None
    period: Optional[str] = None


class BatchUploadPayload(BaseModel):
    """批次上傳請求 body — 欄位可為空（AI 解析結果直接匯入）"""
    records: list[AIProjectRecord]


class AIParseResult(BaseModel):
    """AI 解析結果，供前端下載 JSON 後批次匯入"""
    parsed: list[AIProjectRecord]
    raw_text: str
    warnings: list[str] = []
