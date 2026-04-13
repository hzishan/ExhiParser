export interface Vendor {
  Id: number;
  vendor_name: string;
  services: string;
  contact_name: string;
  contact_phone: string;
  contact_email: string;
  details?: string;
  notes?: string;
}

export type VendorCreate = Omit<Vendor, "Id">;

export interface AIVendorRecord {
  vendor_name?: string;
  services?: string;
  contact_name?: string;
  contact_phone?: string;
  contact_email?: string;
  details?: string;
  notes?: string;
}

export interface AIParseResult {
  parsed: AIVendorRecord[];
  raw_text: string;
  warnings: string[];
}

export interface BatchUploadPayload {
  records: AIVendorRecord[];
}
