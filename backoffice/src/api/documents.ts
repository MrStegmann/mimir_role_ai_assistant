import { apiFetch } from "./client";

export interface DocumentSummary {
  doc_id: string;
  filename: string;
  file_type: "md" | "txt" | "csv";
  status: "indexed" | "error";
  chunk_count: number;
  updated_at: string;
  error_message?: string | null;
  size_bytes?: number | null;
}

export interface DocumentDetailResponse extends DocumentSummary {
  content: string;
}

export async function listDocuments(): Promise<DocumentSummary[]> {
  return apiFetch<DocumentSummary[]>("/admin/documents");
}

export async function uploadDocument(file: File): Promise<DocumentSummary> {
  const formData = new FormData();
  formData.append("file", file);
  return apiFetch<DocumentSummary>("/admin/documents/upload", {
    method: "POST",
    body: formData,
  });
}

export async function getDocument(docId: string): Promise<DocumentDetailResponse> {
  return apiFetch<DocumentDetailResponse>(`/admin/documents/${encodeURIComponent(docId)}`);
}

export async function updateDocument(docId: string, content: string): Promise<DocumentSummary> {
  return apiFetch<DocumentSummary>(`/admin/documents/${encodeURIComponent(docId)}`, {
    method: "PUT",
    body: JSON.stringify({ content }),
  });
}

export async function deleteDocument(docId: string): Promise<void> {
  return apiFetch<void>(`/admin/documents/${encodeURIComponent(docId)}`, {
    method: "DELETE",
  });
}
