import axios from "axios";
import type { Vendor, VendorCreate, AIParseResult, BatchUploadPayload } from "../types/vendor";
import type { Project, ProjectCreate, BatchUploadPayload as ProjectBatchPayload } from "../types/project";

const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1",
  timeout: 60_000,
});

// ── Vendors ──────────────────────────────────────────────

export const vendorApi = {
  list: (limit = 100, offset = 0) =>
    http.get<{ list: Vendor[]; pageInfo: unknown }>("/vendors/", { params: { limit, offset } }),

  getOne: (id: number) =>
    http.get<Vendor>(`/vendors/${id}`),

  create: (data: VendorCreate) =>
    http.post<Vendor>("/vendors/", data),

  createBulk: (payload: BatchUploadPayload) =>
    http.post("/vendors/bulk", payload),

  update: (id: number, data: Partial<VendorCreate>) =>
    http.patch<Vendor>(`/vendors/${id}`, data),

  delete: (id: number) =>
    http.delete(`/vendors/${id}`),

  searchByService: (keyword: string) =>
    http.get("/vendors/search/service", { params: { keyword } }),

  searchByNames: (names: string[]) =>
    http.post<Vendor[]>("/vendors/search/by-names", names),
};

// ── Projects ──────────────────────────────────────────────

export const projectApi = {
  list: (limit = 100, offset = 0) =>
    http.get<{ list: Project[]; pageInfo: unknown }>("/projects/", { params: { limit, offset } }),

  getOne: (id: number) =>
    http.get<Project>(`/projects/${id}`),

  create: (data: ProjectCreate) =>
    http.post<Project>("/projects/", data),

  createBulk: (payload: ProjectBatchPayload) =>
    http.post("/projects/bulk", payload),

  update: (id: number, data: Partial<ProjectCreate>) =>
    http.patch<Project>(`/projects/${id}`, data),

  delete: (id: number) =>
    http.delete(`/projects/${id}`),
};

// ── AI Parser ─────────────────────────────────────────────

const httpParser = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1",
  timeout: 600_000, // 10 min — image parsing can take a long time
});

export const parserApi = {
  parseVendorFile: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return httpParser.post<AIParseResult>("/parser/vendors", form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },

  confirmVendorUpload: (result: AIParseResult) =>
    http.post("/parser/vendors/confirm", result),

  parseProjectFile: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return httpParser.post<import("../types/project").AIParseResult>("/parser/projects", form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },

  confirmProjectUpload: (result: import("../types/project").AIParseResult) =>
    http.post("/parser/projects/confirm", result),
};
