export interface Project {
  Id: number;
  project_name: string;
  project_manager?: string;
  account_manager?: string;
  tech_tags?: string;
  description?: string;
  status?: string;
  buget?: string;
  period?: string;
}

export type ProjectCreate = Omit<Project, "Id">;

export interface AIProjectRecord {
  project_name?: string;
  project_manager?: string;
  account_manager?: string;
  tech_tags?: string;
  description?: string;
  status?: string;
  buget?: string;
  period?: string;
}

export interface AIParseResult {
  parsed: AIProjectRecord[];
  raw_text: string;
  warnings: string[];
}

export interface BatchUploadPayload {
  records: AIProjectRecord[];
}

export const STATUS_OPTIONS = ["規劃中", "進行中", "完成", "暫停"] as const;
