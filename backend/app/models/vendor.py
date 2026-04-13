from pydantic import BaseModel, field_validator
from typing import Optional


class VendorBase(BaseModel):
    vendor_name: str
    services: str                       # 逗號分隔，如 "網頁設計, 攝影"
    contact_name: str
    contact_phone: str
    contact_email: str
    details: Optional[str] = None       # 細節說明，如廠商官網 / 資料連結
    notes: Optional[str] = None         # 備註

    @field_validator("vendor_name", "contact_name", "contact_phone", "contact_email")
    @classmethod
    def not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("此欄位不能為空")
        return v.strip()


class VendorCreate(VendorBase):
    """新增廠商（單筆 / 批次共用）"""
    pass


class VendorResponse(VendorBase):
    """從 NocoDB 取得的廠商資料（含 row id）"""
    Id: int

    class Config:
        populate_by_name = True


class AIVendorRecord(BaseModel):
    """AI 解析出的廠商資料 — 所有欄位皆可為空，不做強制驗證"""
    vendor_name: Optional[str] = None
    services: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    details: Optional[str] = None
    notes: Optional[str] = None


class BatchUploadPayload(BaseModel):
    """批次上傳請求 body — 欄位可為空（AI 解析結果直接匯入）"""
    records: list[AIVendorRecord]


class AIParseResult(BaseModel):
    """AI 解析結果，供前端下載 JSON 後批次匯入"""
    parsed: list[AIVendorRecord]
    raw_text: str
    warnings: list[str] = []
