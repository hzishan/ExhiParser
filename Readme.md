# VRM — Vendor & Project Relationship Manager

廠商與專案資訊管理系統，整合 NocoDB 作為資料庫，支援 AI 文件解析批次匯入。

---

## 技術架構

```
┌─────────────────────────────────────────────────────────┐
│  Browser                                                │
│  React 18 + Vite + Ant Design 5                        │
│  :5173                                                  │
└──────────────────────┬──────────────────────────────────┘
                       │ HTTP (Axios)
┌──────────────────────▼──────────────────────────────────┐
│  Backend                                                │
│  FastAPI + Uvicorn  :8000                               │
│                                                         │
│  routers/   → REST 端點（/vendors, /projects, /parser） │
│  services/  → 業務邏輯（CRUD、AI 解析）                  │
│  models/    → Pydantic 資料驗證（嚴格 / 寬鬆兩套）       │
│  core/      → NocoDB HTTP client、設定讀取              │
└──────────────┬──────────────────┬───────────────────────┘
               │ xc-token REST    │ API Key
┌──────────────▼──────┐  ┌────────▼───────────────────────┐
│  NocoDB 0.3xx       │  │  LLM Provider（擇一）            │
│  Docker :8080       │  │  Claude / Gemini / Ollama / vLLM │
└─────────────────────┘  └────────────────────────────────┘
```

### 目錄結構

```
VRM/
├── backend/
│   ├── app/
│   │   ├── core/
│   │   │   ├── config.py            # pydantic-settings，讀 .env
│   │   │   └── nocodb_client.py     # NocoDB v2 HTTP client（async httpx）
│   │   ├── models/
│   │   │   ├── vendor.py            # VendorBase / VendorCreate / AIVendorRecord / AIParseResult
│   │   │   └── project.py           # ProjectBase / ProjectCreate / AIProjectRecord / AIParseResult
│   │   ├── services/
│   │   │   ├── base_service.py      # 抽象 CRUD（list / get / create / update / delete）
│   │   │   ├── vendor_service.py    # 繼承 BaseService，加廠商特有邏輯
│   │   │   ├── project_service.py   # 同上，專案
│   │   │   └── ai_parser_service.py # 多 Provider LLM 解析
│   │   ├── routers/
│   │   │   ├── vendors.py           # CRUD + bulk + search
│   │   │   ├── projects.py          # CRUD + bulk
│   │   │   └── parser.py            # 上傳文件 → AI 解析
│   │   └── main.py                  # FastAPI app、CORS、router 掛載
│   ├── .env                         # 機密設定（不進 git）
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── types/
│       │   ├── vendor.ts            # Vendor / VendorCreate / AIVendorRecord / AIParseResult
│       │   └── project.ts           # Project / ProjectCreate / AIProjectRecord / STATUS_OPTIONS
│       ├── services/
│       │   └── api.ts               # vendorApi / projectApi / parserApi（Axios）
│       ├── components/
│       │   ├── vendors/VendorForm.tsx
│       │   ├── projects/ProjectForm.tsx
│       │   └── ai/DocParser.tsx     # 文件上傳 → AI 解析 → 預覽 / 匯入
│       ├── pages/
│       │   ├── VendorsPage.tsx
│       │   └── ProjectsPage.tsx
│       └── App.tsx
└── tools/
    └── nocodb_vendor_faker.py       # tkinter GUI 產假資料（開發用）
```

---

## Quickstart（本地開發）

### 前置需求

| 工具 | 版本 |
|---|---|
| Python | 3.11+ |
| Node.js | 18+ |
| NocoDB | 已用 Docker 獨立執行於 :8080 |

### Step 1 — 取得 NocoDB 資訊

1. 開啟 `http://localhost:8080`，登入 NocoDB
2. **Team & Settings → API Tokens** → 建立 token
3. 開啟 Vendors table，從 URL 取得 Table ID（格式：`mr_xxxxxxxx`）
4. 同樣取得 Projects table ID

### Step 2 — 設定 Backend 環境變數

```bash
cd backend
copy .env.example .env   # Windows / cp .env.example .env（Mac/Linux）
```

編輯 `backend/.env`：

```env
NOCODB_BASE_URL=http://localhost:8080
NOCODB_API_TOKEN=你的_API_Token
NOCODB_VENDOR_TABLE_ID=廠商_table_id
NOCODB_PROJECT_TABLE_ID=專案_table_id

LLM_PROVIDER=使用的_provider   #（預設 claude），可選 gemini、ollama、vllm 

GEMINI_API_KEY=AIza... # API KEY / URL 設定
# ANTHROPIC_API_KEY=sk-ant-...
# OLLAMA_BASE_URL=http://localhost:11434
# VLLM_BASE_URL=http://localhost:8001/v1

GEMINI_MODEL=gemini-2.0-flash  # Model 挑選
# ANTHROPIC_MODEL=claude-opus-4-6
# OLLAMA_MODEL=llama3.2-vision
# VLLM_MODEL=your-model-name
```

### Step 3 — 啟動 Backend

```bash
# 在專案根目錄
.venv/Scripts/activate                    # Windows
pip install -r backend/requirements.txt
pip install google-genai                  # 若使用 Gemini
uvicorn backend.app.main:app --reload --port 8000
```

- API Swagger：`http://localhost:8000/docs`

### Step 4 — 啟動 Frontend

```bash
cd frontend
npm install
npm run dev
```

開啟 `http://localhost:5173`

---

## 廠商管理（Vendors）

### NocoDB 欄位

在 NocoDB Vendors table 中需建立以下欄位：

| 欄位名稱 | NocoDB 類型 | 說明 |
|---|---|---|
| `vendor_name` | Text（Title） | 廠商名稱 |
| `services` | Text | 服務項目（逗號分隔，如 `網頁設計, 攝影`） |
| `contact_name` | Text | 聯絡人姓名 |
| `contact_phone` | Text | 電話 |
| `contact_email` | Text | Email |
| `details` | Text | 細節說明（廠商官網、資料連結等） |
| `notes` | Long Text | 備註 |

### Backend — Pydantic 模型設計

廠商有兩套 Pydantic model，對應不同情境：

| Model | 用途 | 必填欄位 |
|---|---|---|
| `VendorCreate` | 單筆手動新增（表單送出） | vendor_name、contact_name、contact_phone、contact_email |
| `AIVendorRecord` | AI 解析 / 批次上傳 | 全部 Optional，不驗證空值 |

設計原則：手動填表應確保基本資料完整；AI 解析或批次匯入允許欄位為空，由使用者事後在 NocoDB 補齊。

### Backend — REST API

| 方法 | 路徑 | 說明 |
|---|---|---|
| `GET` | `/api/v1/vendors/` | 取得廠商列表（支援 limit / offset） |
| `GET` | `/api/v1/vendors/{id}` | 取得單筆廠商 |
| `POST` | `/api/v1/vendors/` | 新增單筆（嚴格驗證） |
| `POST` | `/api/v1/vendors/bulk` | 批次新增（允許欄位為空） |
| `PATCH` | `/api/v1/vendors/{id}` | 更新廠商資料 |
| `DELETE` | `/api/v1/vendors/{id}` | 刪除廠商 |
| `GET` | `/api/v1/vendors/search/service` | 依服務關鍵字搜尋 |

> **NocoDB 0.3xx 注意事項**
> - POST 須送陣列 `[{...}]`，不可送單一物件（否則視為 upsert 觸發 PK 錯誤）
> - DELETE / PATCH 須在 body 帶 `[{"Id": row_id}]`，不支援 URL 路徑帶 id

### Frontend — VendorsPage

頁面包含兩個 Tab：

**廠商列表 Tab**
- 表格顯示所有欄位：廠商名稱、服務項目（Tags）、聯絡人、電話、Email、細節說明（http 開頭自動轉連結）、備註
- **新增廠商**：開啟 Modal 表單，必填欄位有前端驗證
- **編輯廠商**：點擊列表中的「編輯」，載入現有資料到 Modal 表單
- **刪除廠商**：Popconfirm 二次確認後刪除
- **批次上傳 JSON**：選取 JSON 檔案（格式見下方），呼叫 `/bulk` 端點

**批次上傳 JSON 格式**（欄位皆可為 null）：
```json
[
  {
    "vendor_name": "○○設計",
    "services": "網頁設計, UI/UX",
    "contact_name": "王小明",
    "contact_phone": "02-1234-5678",
    "contact_email": "wang@example.com",
    "details": "https://example.com",
    "notes": null
  }
]
```

**AI 文件解析 Tab**
- 詳見下方「AI 文件解析」章節

---

## AI 文件解析（DocParser）

### 支援格式

| 格式 | 處理方式 |
|---|---|
| `.pdf` | PyMuPDF 提取全文 |
| `.docx` / `.doc` | python-docx 提取段落文字 + 從 ZIP 結構提取所有嵌入圖片（名片等） |
| `.png` `.jpg` `.jpeg` `.webp` `.gif` | 直接以 base64 送 vision |
| `.txt` | 直接讀取文字 |

### 解析流程

```
使用者上傳文件
       ↓
Backend 擷取文字 + 圖片
  PDF  → 全文文字
  docx → 段落文字 + word/media/ 內所有圖片（含名片掃描）
  圖片 → base64
       ↓
送 LLM（System Prompt 要求回傳 JSON 陣列）
       ↓
_parse_json() 容錯解析（自動去除 markdown code fence）
       ↓
回傳 AIParseResult 給前端
       ↓
前端顯示預覽表格（可編輯、可刪除列）
       ↓
  ┌─────────────┬───────────────────┐
  │ 直接匯入     │  下載 JSON         │
  │ POST /bulk  │  存檔後手動上傳     │
  └─────────────┴───────────────────┘
```

### LLM Provider

由 `LLM_PROVIDER` 環境變數控制，無須改程式碼：

| Provider | 環境變數 | 備註 |
|---|---|---|
| `claude` | `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | 預設 `claude-opus-4-6` |
| `gemini` | `GEMINI_API_KEY`, `GEMINI_MODEL` | `gemini-*` 支援 system prompt；`gemma-*` 不支援（自動改為 user message 前置） |
| `ollama` | `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | 本地端；建議使用有 vision 能力的 model |
| `vllm` | `VLLM_BASE_URL`, `VLLM_MODEL`, `VLLM_API_KEY` | OpenAI-compatible 端點 |

### AIVendorRecord 欄位（解析輸出）

所有欄位皆 Optional，AI 找不到時填 `null`：

```json
{
  "vendor_name": "公司名稱",
  "services": "服務項目，逗號分隔",
  "contact_name": "聯絡人姓名",
  "contact_phone": "電話",
  "contact_email": "Email",
  "details": "官網或資料連結",
  "notes": "其他備註"
}
```

---

## NocoDB Table 欄位速查

### Vendors

| 欄位 | 類型 | 說明 |
|---|---|---|
| `vendor_name` | Text（Title） | 廠商名稱 |
| `services` | Text | 服務項目（逗號分隔） |
| `contact_name` | Text | 聯絡人 |
| `contact_phone` | Text | 電話 |
| `contact_email` | Text | Email |
| `details` | Text | 細節說明（官網、連結） |
| `notes` | Long Text | 備註 |

### Projects

| 欄位 | 類型 | 說明 |
|---|---|---|
| `project_name` | Text（Title） | 專案名稱 |
| `project_manager` | Text | PM |
| `account_manager` | Text | AM（需手動新增） |
| `tech_tags` | Text | 技術標籤（逗號分隔） |
| `description` | Long Text | 專案描述 |
| `status` | Text | 規劃中／進行中／完成／暫停 |
| `buget` | Text | 預算（NocoDB 欄位名稱有拼字，保留原名） |
| `period` | Text | 時程（如 `2026-Q2`） |

---

## Docker 部署（選用）

NocoDB 已獨立運行時，只需啟動 Backend container：

```bash
# backend/.env 中將 NOCODB_BASE_URL 改為：
# NOCODB_BASE_URL=http://host.docker.internal:8080

docker-compose up --build backend
```

Frontend 可用 `npm run build` 產出靜態檔，交由 Nginx 或任何靜態伺服器托管。
