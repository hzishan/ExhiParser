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

VENDOR_SYSTEM_PROMPT = """
你是一個資料擷取助手。
使用者會給你文字（來自 PDF/Word）和/或圖片（名片、截圖），請從中找出所有「廠商資料」，
並以 JSON 陣列回傳，每筆格式如下：
{
  "vendor_name": "公司名稱",
  "services": "服務項目，逗號分隔",
  "contact_name": "聯絡人姓名",
  "contact_phone": "電話",
  "contact_email": "Email",
  "details": "細節說明，如官網網址、資料連結等",
  "notes": "其他備註，找不到填 null"
}
若有欄位找不到，填 null。圖片中若有名片，請逐一解析每張名片。
回傳格式：{"parsed": [...], "warnings": ["不確定的欄位說明"]}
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
"""

# ── Helpers ────────────────────────────────────────────────────────────────────

def _parse_json(raw: str) -> dict:
    """從 LLM 回應中提取 JSON，容忍 markdown code fence 包裝。"""
    raw = raw.strip()
    if not raw:
        raise ValueError("LLM returned empty response")
    if raw.startswith("```"):
        lines = raw.splitlines()
        raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
    return json.loads(raw.strip())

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
            max_tokens=4096,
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
            json={"model": self._model, "messages": messages, "stream": False, "format": "json"},
            timeout=120,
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

    def _extract_docx_content(self, file_bytes: bytes) -> tuple[str, Images]:
        """提取 docx 的段落文字 + 所有嵌入圖片（名片等）"""
        doc = docx.Document(io.BytesIO(file_bytes))
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())

        images: Images = []
        _MIME_MAP = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                     "gif": "image/gif", "webp": "image/webp"}
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            for name in zf.namelist():
                if name.startswith("word/media/"):
                    ext = name.rsplit(".", 1)[-1].lower()
                    mime = _MIME_MAP.get(ext)
                    if mime:
                        img_b64 = base64.standard_b64encode(zf.read(name)).decode()
                        images.append((img_b64, mime))

        return text, images

    def _prepare_inputs(self, filename: str, file_bytes: bytes) -> tuple[str | None, Images]:
        """回傳 (text, images)，images = [(base64, mime_type), ...]"""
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

    async def parse_vendors(self, filename: str, file_bytes: bytes) -> VendorParseResult:
        text, images = self._prepare_inputs(filename, file_bytes)
        result = self._provider.complete_json(VENDOR_SYSTEM_PROMPT, text, images)

        vendors = [AIVendorRecord(**r) for r in result.get("parsed", [])]
        img_note = f"（含 {len(images)} 張圖片）" if images else ""
        return VendorParseResult(
            parsed=vendors,
            raw_text=(text or "") + img_note,
            warnings=result.get("warnings", []),
        )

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
