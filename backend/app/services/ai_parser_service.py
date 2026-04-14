"""
AI 解析服務
支援：PDF、Word (.docx，含嵌入圖片)、圖片（PNG/JPG）→ 廠商 / 專案結構化資料
LLM Provider：claude | gemini | ollama | vllm（由 settings.llm_provider 控制）
"""
import base64
import io
import json
import zipfile
from abc import ABC, abstractmethod
from pathlib import Path

import fitz          # PyMuPDF
import docx

from ..core.config import settings
from ..models.vendor import AIVendorRecord, AIParseResult as VendorParseResult
from ..models.project import AIProjectRecord, AIParseResult as ProjectParseResult

# ── System Prompts ─────────────────────────────────────────────────────────────

VENDOR_TEXT_PROMPT = """
你是一個廠商資料擷取助手。
使用者會給你文字內容（來自 PDF/Word），請找出所有廠商聯絡資料。

【輸出規則】
1. 每一筆 = 一位聯絡人。同一家公司有多位聯絡人，就輸出多筆（vendor_name 相同）。
2. 找不到的欄位填 null，不要猜測。

每筆格式：
{
  "vendor_name": "公司名稱",
  "services": "服務項目，逗號分隔，找不到填 null",
  "contact_name": "聯絡人姓名",
  "contact_phone": "電話",
  "contact_email": "Email",
  "details": "官網網址或資料連結，找不到填 null",
  "notes": "其他備註，找不到填 null"
}

回傳格式：{"parsed": [...], "warnings": ["任何不確定或需說明的事項"]}
只回傳 JSON，不要加任何說明文字。
【語言規定】所有欄位值一律使用繁體中文，禁止輸出簡體字。
"""

# 分段統一 prompt：文字 + 圖片一起處理，帶入已知廠商清單（第一段傳 []）
VENDOR_SECTION_PROMPT = """
【語言規定】所有輸出欄位值一律使用繁體中文（台灣用字），嚴禁輸出簡體字。

你是一個廠商資料擷取助手。
目前已找到的廠商清單如下（第一次解析時為空陣列）：
{known_vendors_json}

請從以下這段文字內容與圖片中，找出廠商聯絡資料，並依規則輸出：
1. 廠商名稱與清單中某筆相符（忽略大小寫/空格/法人後綴）→ 輸出該筆，只補充原本為 null 的欄位，已有值的欄位不要變動
2. 清單中沒有的新廠商 → 完整輸出
3. 若文字或圖片中完全找不到任何廠商聯絡資訊 → 回傳空 parsed 陣列

每筆格式（找不到的欄位填 null，每位聯絡人獨立一筆）：
{{
  "vendor_name": "公司名稱",
  "services": "服務項目，逗號分隔",
  "contact_name": "聯絡人姓名",
  "contact_phone": "電話號碼",
  "contact_email": "Email",
  "details": "官網網址或資料連結",
  "notes": "其他備註"
}}

回傳格式：{{"parsed": [...], "warnings": []}}
只回傳 JSON，不要加任何說明文字。
"""

PROJECT_SYSTEM_PROMPT = """
你是一個資料擷取助手。
使用者會給你一段文字（來自專案文件），請從中找出「專案資料」，
並以 JSON 陣列回傳，每筆格式如下：
{
  "project_name": "專案名稱",
  "project_manager": "PM 姓名或 null",
  "account_manager": "AM 業務姓名或 null",
  "tech_tags": "技術標籤，逗號分隔，找不到填 null",
  "description": "專案描述",
  "status": "規劃中 / 進行中 / 完成 / 暫停",
  "buget": "預算字串，例如 500000 或 50萬，找不到填 null",
  "period": "時程字串，例如 2026-Q2 或 2026-04~2026-09，找不到填 null"
}
若有欄位找不到，填 null。
回傳格式：{"parsed": [...], "warnings": ["不確定的欄位說明"]}
只回傳 JSON，不要加任何說明文字。
【語言規定】所有欄位值一律使用繁體中文，禁止輸出簡體字。
"""

# ── Helpers ────────────────────────────────────────────────────────────────────

def _vendor_name_key(name: str) -> str:
    """正規化廠商名稱：小寫、去除常見法人後綴與空白"""
    import re
    name = name.strip().lower()
    # 去除常見公司後綴，方便比對
    name = re.sub(r'[\s\u3000]*(股份有限公司|有限公司|有限责任公司|corporation|corp\.?|inc\.?|ltd\.?|co\.,?\s*ltd\.?)$', '', name)
    return name.strip()

def _find_similar_key(key: str, merged: dict, threshold: float = 0.75) -> str | None:
    """在 merged 中找相似的廠商名 key，找不到回傳 None"""
    from difflib import SequenceMatcher
    if key in merged:
        return key
    for existing in merged:
        # 子字串包含關係（縮寫 vs 全名）
        if key and existing and (key in existing or existing in key):
            return existing
        # 字元相似度
        if key and existing and SequenceMatcher(None, key, existing).ratio() >= threshold:
            return existing
    return None

def _chunk_text(text: str, chunk_size: int = 4000) -> list[str]:
    """按換行切割文字，讓每段不超過 chunk_size 字元，避免 LLM context 截斷"""
    if len(text) <= chunk_size:
        return [text]
    chunks: list[str] = []
    lines = text.split("\n")
    current: list[str] = []
    current_len = 0
    for line in lines:
        line_len = len(line) + 1
        if current_len + line_len > chunk_size and current:
            chunks.append("\n".join(current))
            current = [line]
            current_len = line_len
        else:
            current.append(line)
            current_len += line_len
    if current:
        chunks.append("\n".join(current))
    return chunks

def _parse_json(raw: str) -> dict:
    """從 LLM 回應中提取 JSON，容忍 markdown code fence 與輸出截斷。"""
    import re
    raw = raw.strip()
    if not raw:
        raise ValueError("LLM returned empty response")
    if raw.startswith("```"):
        lines = raw.splitlines()
        raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
    raw = raw.strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # 輸出被截斷時，嘗試撈回 parsed 陣列中已完整的物件
        matches = re.findall(r'\{[^{}]*\}', raw)
        recovered = []
        for m in matches:
            try:
                obj = json.loads(m)
                # 過濾掉只有 warnings 的物件
                if any(k in obj for k in ("vendor_name", "project_name", "contact_name")):
                    recovered.append(obj)
            except json.JSONDecodeError:
                pass
        if recovered:
            return {"parsed": recovered, "warnings": ["⚠️ LLM 輸出被截斷，已撈回部分資料"]}
        raise

# Images type alias: list of (base64_str, mime_type)
Images = list[tuple[str, str]]

# ── Base Provider ──────────────────────────────────────────────────────────────

class BaseLLMProvider(ABC):
    @abstractmethod
    def complete_json(
        self,
        system: str,
        text: str | None,
        images: Images,
    ) -> dict:
        """呼叫 LLM，強制回傳解析後的 dict。images = [(base64, mime_type), ...]"""

# ── Claude ─────────────────────────────────────────────────────────────────────

class ClaudeProvider(BaseLLMProvider):
    def __init__(self):
        import anthropic
        self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    def complete_json(self, system, text, images: Images) -> dict:
        content: list = []
        for img_b64, img_mime in images:
            content.append({
                "type": "image",
                "source": {"type": "base64", "media_type": img_mime, "data": img_b64},
            })
        if text:
            content.append({"type": "text", "text": text})
        if not content:
            content = [{"type": "text", "text": "請解析文件中的資料"}]

        resp = self._client.messages.create(
            model=settings.anthropic_model,
            max_tokens=8192,
            system=system,
            messages=[{"role": "user", "content": content}],
        )
        return _parse_json(resp.content[0].text)

# ── Gemini ─────────────────────────────────────────────────────────────────────

_GEMINI_FULL_FEATURE_PREFIX = "gemini-"   # gemma-* 不支援 system_instruction

class GeminiProvider(BaseLLMProvider):
    def __init__(self):
        from google import genai
        api_key = settings.gemini_api_key
        self._client = genai.Client(api_key=api_key)
        self._model_name = settings.gemini_model

    def complete_json(self, system, text, images: Images) -> dict:
        import base64 as _b64
        from google.genai import types

        supports_system = self._model_name.startswith(_GEMINI_FULL_FEATURE_PREFIX)

        contents: list = []
        if not supports_system:
            contents.append(system)

        for img_b64, img_mime in images:
            contents.append(types.Part.from_bytes(
                data=_b64.b64decode(img_b64),
                mime_type=img_mime,
            ))

        if text:
            contents.append(text)

        if not contents or (not supports_system and len(contents) == 1):
            contents.append("請解析文件中的資料")

        cfg = types.GenerateContentConfig(
            system_instruction=system if supports_system else None,
            response_mime_type="application/json" if supports_system else None,
            max_output_tokens=8192,
        )

        resp = self._client.models.generate_content(
            model=self._model_name,
            contents=contents,
            config=cfg,
        )
        return _parse_json(resp.text)

# ── Ollama ─────────────────────────────────────────────────────────────────────

class OllamaProvider(BaseLLMProvider):
    def __init__(self):
        self._base_url = settings.ollama_base_url.rstrip("/")
        self._model = settings.ollama_model

    def complete_json(self, system, text, images: Images) -> dict:
        import httpx
        user_msg: dict = {"role": "user", "content": text or "請解析文件中的資料"}
        if images:
            user_msg["images"] = [img_b64 for img_b64, _ in images]
        messages = [{"role": "system", "content": system}, user_msg]

        resp = httpx.post(
            f"{self._base_url}/api/chat",
            json={
                "model": self._model,
                "messages": messages,
                "stream": False,
                "format": "json",
                "options": {"num_ctx": 16384, "num_predict": 8192},
            },
            timeout=600,
        )
        resp.raise_for_status()
        return _parse_json(resp.json()["message"]["content"])

# ── vLLM ───────────────────────────────────────────────────────────────────────

class VLLMProvider(BaseLLMProvider):
    def __init__(self):
        from openai import OpenAI
        self._client = OpenAI(base_url=settings.vllm_base_url, api_key=settings.vllm_api_key)
        self._model = settings.vllm_model

    def complete_json(self, system, text, images: Images) -> dict:
        user_content: list = []
        for img_b64, img_mime in images:
            user_content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{img_mime};base64,{img_b64}"},
            })
        if text:
            user_content.append({"type": "text", "text": text})
        if not user_content:
            user_content = [{"type": "text", "text": "請解析文件中的資料"}]

        resp = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ],
            response_format={"type": "json_object"},
            max_tokens=4096,
        )
        return _parse_json(resp.choices[0].message.content)

# ── Factory ────────────────────────────────────────────────────────────────────

def _build_provider() -> BaseLLMProvider:
    p = settings.llm_provider.lower()
    if p == "claude":  return ClaudeProvider()
    if p == "gemini":  return GeminiProvider()
    if p == "ollama":  return OllamaProvider()
    if p == "vllm":    return VLLMProvider()
    raise ValueError(f"Unknown LLM provider: {p!r}. Choose from: claude, gemini, ollama, vllm")

# ── Service ────────────────────────────────────────────────────────────────────

class AIParserService:
    def __init__(self) -> None:
        self._provider = _build_provider()

    # ── 文字 / 圖片擷取 ───────────────────────────────────

    def _extract_pdf_text(self, file_bytes: bytes) -> str:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        return "\n".join(page.get_text() for page in doc)

    def _extract_pdf_sections(self, file_bytes: bytes) -> list[tuple[str, Images]]:
        """PDF 按頁切段，每頁文字 + 嵌入圖片"""
        _MIME_MAP = {
            "png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg",
            "gif": "image/gif", "webp": "image/webp",
        }
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        sections: list[tuple[str, Images]] = []
        for page in doc:
            text = page.get_text().strip()
            images: Images = []
            for img in page.get_images(full=True):
                xref = img[0]
                try:
                    base_img = doc.extract_image(xref)
                    mime = _MIME_MAP.get(base_img.get("ext", ""), "image/png")
                    img_b64 = base64.standard_b64encode(base_img["image"]).decode()
                    images.append((img_b64, mime))
                except Exception:
                    pass
            if text or images:
                sections.append((text, images))
        print(f"[pdf] {len(doc)} 頁，切分為 {len(sections)} 段，圖片分布：{[len(imgs) for _,imgs in sections]}")
        return sections if sections else [("", [])]

    def _extract_docx_content(self, file_bytes: bytes) -> tuple[str, Images]:
        """提取 docx 的所有文字（段落 + 表格）+ 嵌入圖片"""
        doc = docx.Document(io.BytesIO(file_bytes))

        text_parts: list[str] = []
        # 段落文字
        for p in doc.paragraphs:
            if p.text.strip():
                text_parts.append(p.text.strip())
        # 表格文字（很多 Word 文件的聯絡資訊在表格裡）
        for table in doc.tables:
            for row in table.rows:
                row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_cells:
                    text_parts.append(" | ".join(row_cells))

        text = "\n".join(text_parts)

        images: Images = []
        skipped: list[str] = []
        _MIME_MAP = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                     "gif": "image/gif", "webp": "image/webp", "bmp": "image/png"}
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            media_files = [n for n in zf.namelist() if n.startswith("word/media/")]
            for name in media_files:
                ext = name.rsplit(".", 1)[-1].lower()
                mime = _MIME_MAP.get(ext)
                if mime:
                    img_data = zf.read(name)
                    if ext == "bmp":
                        # BMP 轉 PNG（VLM 不一定接受 BMP）
                        try:
                            from PIL import Image as PILImage
                            buf = io.BytesIO()
                            PILImage.open(io.BytesIO(img_data)).save(buf, format="PNG")
                            img_data = buf.getvalue()
                        except Exception:
                            pass  # 轉換失敗就直接用原始資料
                    img_b64 = base64.standard_b64encode(img_data).decode()
                    images.append((img_b64, mime))
                else:
                    skipped.append(name.split("/")[-1])

        # 偵測外部連結圖片（文繞圖連結模式，ZIP 裡不存在實體）
        linked_images: list[str] = []
        try:
            import xml.etree.ElementTree as ET
            rels_path = "word/_rels/document.xml.rels"
            if rels_path in zf.namelist():
                root = ET.fromstring(zf.read(rels_path))
                ns = "http://schemas.openxmlformats.org/package/2006/relationships"
                img_type = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
                for rel in root.findall(f"{{{ns}}}Relationship"):
                    if rel.attrib.get("Type") == img_type and rel.attrib.get("TargetMode") == "External":
                        linked_images.append(rel.attrib.get("Target", ""))
        except Exception:
            pass

        print(f"[docx] 段落+表格文字 {len(text)} 字，圖片 {len(images)} 張，media 共 {len(media_files)} 個檔案"
              + (f"；跳過（不支援格式）：{skipped}" if skipped else "")
              + (f"；⚠️ 外部連結圖片（無法讀取）：{len(linked_images)} 張 → {linked_images}" if linked_images else ""))

        return text, images

    def _extract_docx_sections(self, file_bytes: bytes, chunk_chars: int = 600, max_images: int = 3) -> list[tuple[str, Images]]:
        """
        按文件順序切出「段落」，每段包含 (文字, 嵌入圖片清單)。
        文字超過 chunk_chars 才切段；圖片跟著所在的文字段走。
        """
        _W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        _A = "http://schemas.openxmlformats.org/drawingml/2006/main"
        _R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        _MIME_CT = {
            "image/png": "image/png", "image/jpeg": "image/jpeg",
            "image/gif": "image/gif", "image/webp": "image/webp",
            "image/bmp": "image/png",
        }

        doc_obj = docx.Document(io.BytesIO(file_bytes))

        # rId → (blob, mime)
        rel_map: dict[str, tuple[bytes, str]] = {}
        for rId, rel in doc_obj.part.rels.items():
            if "image" in rel.reltype.lower():
                try:
                    blob = rel.target_part.blob
                    mime = _MIME_CT.get(rel.target_part.content_type, "image/png")
                    rel_map[rId] = (blob, mime)
                except Exception:
                    pass

        sections: list[tuple[str, Images]] = []
        cur_text: list[str] = []
        cur_imgs: Images = []
        cur_len = 0

        def _flush():
            nonlocal cur_text, cur_imgs, cur_len
            if cur_text or cur_imgs:
                sections.append(("\n".join(cur_text), cur_imgs))
            cur_text, cur_imgs, cur_len = [], [], 0

        def _add_para(elem):
            nonlocal cur_len
            text = "".join(
                n.text or "" for n in elem.iter() if n.tag == f"{{{_W}}}t"
            ).strip()
            for blip in elem.iter(f"{{{_A}}}blip"):
                rId = blip.get(f"{{{_R}}}embed")
                if rId and rId in rel_map:
                    blob, mime = rel_map[rId]
                    cur_imgs.append((base64.standard_b64encode(blob).decode(), mime))
            if text:
                cur_text.append(text)
                cur_len += len(text) + 1

        def _add_table(elem):
            nonlocal cur_len
            for tr in elem.iter(f"{{{_W}}}tr"):
                cells = [
                    "".join(n.text or "" for n in tc.iter() if n.tag == f"{{{_W}}}t").strip()
                    for tc in tr.iter(f"{{{_W}}}tc")
                ]
                cells = [c for c in cells if c]
                if cells:
                    row = " | ".join(cells)
                    cur_text.append(row)
                    cur_len += len(row) + 1

        for elem in doc_obj.element.body:
            local = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
            if local == "p":
                _add_para(elem)
            elif local == "tbl":
                _add_table(elem)
            # 文字超限 或 圖片達上限 → 切段
            if cur_len >= chunk_chars or len(cur_imgs) >= max_images:
                _flush()

        _flush()

        if not sections:
            sections = [("", [])]

        total_imgs = sum(len(imgs) for _, imgs in sections)
        print(f"[docx] 切分為 {len(sections)} 段，圖片分布：{[len(imgs) for _,imgs in sections]}，共 {total_imgs} 張")
        return sections

    def _extract_sections(self, filename: str, file_bytes: bytes) -> tuple[list[tuple[str, Images]], str]:
        """
        統一入口：依副檔名切出 (text, images) 段落清單，以及段落計數單位名稱。
        回傳 (sections, unit) — unit 用於 SSE 訊息（「段」/「頁」/「檔」）
        """
        ext = Path(filename).suffix.lower()

        if ext in (".docx", ".doc"):
            return self._extract_docx_sections(file_bytes), "段"

        if ext == ".pdf":
            return self._extract_pdf_sections(file_bytes), "頁"

        if ext in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            mime_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                        ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}
            mime = mime_map.get(ext, "image/png")
            b64 = base64.standard_b64encode(file_bytes).decode()
            return [("", [(b64, mime)])], "檔"

        # .txt 或其他文字格式：按 chunk_size 切段
        text = file_bytes.decode("utf-8", errors="ignore")
        chunks = _chunk_text(text, chunk_size=4000)
        sections = [(chunk, []) for chunk in chunks]
        print(f"[txt] 切分為 {len(sections)} 段")
        return sections, "段"

    def _prepare_inputs(self, filename: str, file_bytes: bytes) -> tuple[str | None, Images]:
        """回傳 (text, images)，供 parse_projects 使用"""
        ext = Path(filename).suffix.lower()
        if ext == ".pdf":
            return self._extract_pdf_text(file_bytes), []
        if ext in (".docx", ".doc"):
            return self._extract_docx_content(file_bytes)
        if ext in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            mime_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                        ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}
            mime = mime_map.get(ext, "image/png")
            return None, [(base64.standard_b64encode(file_bytes).decode(), mime)]
        return file_bytes.decode("utf-8", errors="ignore"), []

    # ── 對外介面 ──────────────────────────────────────────

    async def parse_vendors_stream(self, filename: str, file_bytes: bytes):
        """SSE 串流版本：按文件順序逐段（文字+圖片一起）解析，累進合併廠商清單"""
        import asyncio

        _VENDOR_FIELDS = ["vendor_name", "services", "contact_name",
                          "contact_phone", "contact_email", "details", "notes"]

        def _ev(data: dict) -> str:
            return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

        def _merge_vendor(merged: dict, v: dict):
            """將 v 合併進 merged（fuzzy match + 補 null 欄位）"""
            key = _vendor_name_key(v.get("vendor_name") or "")
            if not key:
                return
            match = _find_similar_key(key, merged)
            if match:
                for f in _VENDOR_FIELDS:
                    if merged[match].get(f) is None and v.get(f) is not None:
                        merged[match][f] = v[f]
                if match != key:
                    print(f"[merge] 模糊合併：「{v.get('vendor_name')}」→「{merged[match].get('vendor_name')}」")
            else:
                merged[key] = dict(v)

        yield _ev({"stage": "extracting", "message": "正在擷取文件內容…"})

        all_warnings: list[str] = []
        merged: dict[str, dict] = {}   # 跨段累積的廠商清單

        sections, unit = self._extract_sections(filename, file_bytes)
        total = len(sections)

        for i, (sec_text, sec_imgs) in enumerate(sections):
            n_imgs = len(sec_imgs)
            yield _ev({
                "stage": "section",
                "message": f"解析第 {i+1} {unit}／共 {total} {unit}"
                           + (f"（含 {n_imgs} 張圖片）" if n_imgs else "") + "…",
                "current": i + 1,
                "total": total,
            })
            if not sec_text.strip() and not sec_imgs:
                continue
            known_json = json.dumps(list(merged.values()), ensure_ascii=False)
            prompt = VENDOR_SECTION_PROMPT.format(known_vendors_json=known_json)
            last_err = None
            for attempt in range(3):
                try:
                    user_text = ("請以繁體中文輸出。\n\n" + sec_text) if sec_text else "請以繁體中文輸出。"
                    result = self._provider.complete_json(prompt, user_text, sec_imgs)
                    new_vendors = result.get("parsed", [])
                    print(f"[{unit} {i+1}/{total}] 解析出 {len(new_vendors)} 筆"
                          + (f"（{n_imgs} 張圖）" if n_imgs else ""))
                    all_warnings.extend(result.get("warnings", []))
                    for v in new_vendors:
                        _merge_vendor(merged, v)
                    last_err = None
                    break
                except Exception as e:
                    last_err = e
                    is_503 = "503" in str(e) or "UNAVAILABLE" in str(e)
                    if is_503 and attempt < 2:
                        wait = 5 * (attempt + 1)
                        print(f"[{unit} {i+1}] 503，{wait}s 後重試")
                        await asyncio.sleep(wait)
                    else:
                        break
            if last_err:
                print(f"[{unit} {i+1}] 失敗：{last_err}")
                all_warnings.append(f"第 {i+1} {unit}解析失敗：{last_err}")

        yield _ev({"stage": "merging", "message": "整理結果中…"})
        final = list(merged.values())
        total_imgs = sum(len(imgs) for _, imgs in sections)
        print(f"[total] 共 {len(final)} 筆，圖片共 {total_imgs} 張")

        img_note = f"（含 {total_imgs} 張圖片）" if total_imgs else ""
        result_obj = VendorParseResult(
            parsed=[AIVendorRecord(**r) for r in final],
            raw_text=img_note,
            warnings=all_warnings,
        )
        yield _ev({"stage": "done", "result": result_obj.model_dump()})

    async def parse_vendors(self, filename: str, file_bytes: bytes) -> VendorParseResult:
        """非串流包裝，供舊版 endpoint 使用"""
        async for event_str in self.parse_vendors_stream(filename, file_bytes):
            data = json.loads(event_str[6:].strip())
            if data.get("stage") == "done":
                return VendorParseResult(**data["result"])
        raise RuntimeError("Stream ended without result")

    async def parse_projects(self, filename: str, file_bytes: bytes) -> ProjectParseResult:
        text, images = self._prepare_inputs(filename, file_bytes)
        result = self._provider.complete_json(PROJECT_SYSTEM_PROMPT, text, images)

        projects = [AIProjectRecord(**r) for r in result.get("parsed", [])]
        img_note = f"（含 {len(images)} 張圖片）" if images else ""
        return ProjectParseResult(
            parsed=projects,
            raw_text=(text or "") + img_note,
            warnings=result.get("warnings", []),
        )


def get_ai_parser_service() -> AIParserService:
    return AIParserService()
