from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from ..services.ai_parser_service import AIParserService, get_ai_parser_service
from ..services.vendor_service import VendorService, get_vendor_service
from ..services.project_service import ProjectService, get_project_service
from ..models.vendor import AIParseResult as VendorParseResult
from ..models.project import AIParseResult as ProjectParseResult

router = APIRouter(prefix="/parser", tags=["AI Parser"])

ALLOWED_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "image/png", "image/jpeg", "image/webp", "image/gif",
    "text/plain",
}
MAX_SIZE = 100 * 1024 * 1024  # 100 MB


def _validate_file(file: UploadFile) -> None:
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail=f"不支援的檔案類型：{file.content_type}")


@router.post("/vendors", response_model=VendorParseResult)
async def parse_vendor_file(
    file: UploadFile = File(...),
    ai: AIParserService = Depends(get_ai_parser_service),
):
    """上傳文件 → AI 解析 → 回傳廠商資料（尚未寫入 NocoDB，供前端確認）"""
    _validate_file(file)
    content = await file.read()
    if len(content) > MAX_SIZE:
        raise HTTPException(status_code=413, detail="檔案超過 20MB 限制")
    return await ai.parse_vendors(file.filename, content)


@router.post("/vendors/stream")
async def parse_vendor_file_stream(
    file: UploadFile = File(...),
    ai: AIParserService = Depends(get_ai_parser_service),
):
    """SSE 串流版本：逐步回傳解析進度，最後回傳完整結果"""
    _validate_file(file)
    content = await file.read()
    if len(content) > MAX_SIZE:
        raise HTTPException(status_code=413, detail="檔案超過 20MB 限制")
    return StreamingResponse(
        ai.parse_vendors_stream(file.filename, content),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/vendors/confirm", status_code=201)
async def confirm_vendor_upload(
    payload: VendorParseResult,
    vendor_svc: VendorService = Depends(get_vendor_service),
):
    """使用者確認 AI 解析結果後，正式寫入 NocoDB"""
    return await vendor_svc.create_batch(payload.parsed)


@router.post("/projects", response_model=ProjectParseResult)
async def parse_project_file(
    file: UploadFile = File(...),
    ai: AIParserService = Depends(get_ai_parser_service),
):
    """上傳專案文件 → AI 解析 → 回傳專案資料（尚未寫入）"""
    _validate_file(file)
    content = await file.read()
    if len(content) > MAX_SIZE:
        raise HTTPException(status_code=413, detail="檔案超過 20MB 限制")
    return await ai.parse_projects(file.filename, content)


@router.post("/projects/confirm", status_code=201)
async def confirm_project_upload(
    payload: ProjectParseResult,
    project_svc: ProjectService = Depends(get_project_service),
):
    return await project_svc.create_batch(payload.parsed)
