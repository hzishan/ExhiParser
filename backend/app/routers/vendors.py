from fastapi import APIRouter, Depends, HTTPException
from ..models.vendor import VendorCreate, BatchUploadPayload, VendorResponse
from ..services.vendor_service import VendorService, get_vendor_service

router = APIRouter(prefix="/vendors", tags=["Vendors"])


@router.get("/")
async def list_vendors(
    limit: int = 100,
    offset: int = 0,
    svc: VendorService = Depends(get_vendor_service),
):
    return await svc.list_all(limit=limit, offset=offset)


@router.get("/{row_id}")
async def get_vendor(row_id: int, svc: VendorService = Depends(get_vendor_service)):
    try:
        return await svc.get_one(row_id)
    except Exception:
        raise HTTPException(status_code=404, detail="廠商不存在")


@router.post("/", status_code=201)
async def create_vendor(
    vendor: VendorCreate,
    svc: VendorService = Depends(get_vendor_service),
):
    return await svc.create_one(vendor)


@router.post("/bulk", status_code=201)
async def create_vendors_bulk(
    payload: BatchUploadPayload,
    svc: VendorService = Depends(get_vendor_service),
):
    return await svc.create_batch(payload.records)


@router.patch("/{row_id}")
async def update_vendor(
    row_id: int,
    data: dict,
    svc: VendorService = Depends(get_vendor_service),
):
    return await svc.update(row_id, data)


@router.delete("/{row_id}")
async def delete_vendor(row_id: int, svc: VendorService = Depends(get_vendor_service)):
    return await svc.delete(row_id)


@router.get("/search/service")
async def search_by_service(
    keyword: str,
    svc: VendorService = Depends(get_vendor_service),
):
    return await svc.search_by_service(keyword)


@router.post("/search/by-names")
async def search_by_names(
    names: list[str],
    svc: VendorService = Depends(get_vendor_service),
):
    """批次依廠商名稱查詢現有記錄（供前端匯入前去重確認）"""
    return await svc.search_by_names(names)
