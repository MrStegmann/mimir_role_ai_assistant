import React, { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  Edit3,
  FileText,
  Trash2,
  Upload,
} from "lucide-react";
import {
  DocumentSummary,
  deleteDocument,
  getDocument,
  listDocuments,
  updateDocument,
  uploadDocument,
} from "../api/documents";
import { ConfirmModal } from "../components/ConfirmModal";
import { DocumentEditorModal } from "../components/DocumentEditorModal";

const MAX_FILE_BYTES = 5 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".md", ".txt", ".csv"];

export function validateManualFile(file: File): string | null {
  const lower = file.name.toLowerCase();
  if (!ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
    return "Formato no permitido. Solo se aceptan archivos .md, .txt o .csv.";
  }
  if (file.size === 0) {
    return "El archivo está vacío.";
  }
  if (file.size > MAX_FILE_BYTES) {
    return "El archivo supera el límite máximo de 5 MB.";
  }
  return null;
}

export function DocumentsPage() {
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [editorError, setEditorError] = useState<string | null>(null);
  const [editingDoc, setEditingDoc] = useState<{
    doc_id: string;
    filename: string;
    content: string;
  } | null>(null);
  const [pendingDelete, setPendingDelete] = useState<DocumentSummary | null>(null);

  const { data: documents = [], isLoading, isError, error } = useQuery({
    queryKey: ["admin-documents"],
    queryFn: listDocuments,
  });

  const uploadMutation = useMutation({
    mutationFn: uploadDocument,
    onSuccess: () => {
      setUploadError(null);
      void queryClient.invalidateQueries({ queryKey: ["admin-documents"] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : "Error al subir el documento.");
    },
  });

  const saveMutation = useMutation({
    mutationFn: ({ docId, content }: { docId: string; content: string }) =>
      updateDocument(docId, content),
    onSuccess: () => {
      setEditorError(null);
      setEditingDoc(null);
      void queryClient.invalidateQueries({ queryKey: ["admin-documents"] });
    },
    onError: (err) => {
      setEditorError(err instanceof Error ? err.message : "Error al guardar y reindexar.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (docId: string) => deleteDocument(docId),
    onSuccess: () => {
      setPendingDelete(null);
      void queryClient.invalidateQueries({ queryKey: ["admin-documents"] });
    },
  });

  const handleFileSelection = (file: File | undefined) => {
    if (!file) return;
    const validationErr = validateManualFile(file);
    if (validationErr) {
      setUploadError(validationErr);
      return;
    }
    setUploadError(null);
    uploadMutation.mutate(file);
  };

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    const file = event.dataTransfer.files?.[0];
    handleFileSelection(file);
  };

  const openEditor = async (doc: DocumentSummary) => {
    setEditorError(null);
    const detail = await getDocument(doc.doc_id);
    setEditingDoc({
      doc_id: detail.doc_id,
      filename: detail.filename,
      content: detail.content,
    });
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">Gestión del Manual</h1>
          <p className="text-xs text-slate-400">
            Sube, edita o elimina documentos (.md, .txt, .csv, máx. 5 MB) sincronizados con Qdrant.
          </p>
        </div>
      </div>

      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={handleDrop}
        className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-700 bg-slate-900/50 p-6 text-center transition hover:border-amber-500/60"
      >
        <Upload className="mb-2 h-7 w-7 text-amber-400" />
        <p className="text-sm font-medium text-slate-200">
          Arrastra un archivo aquí o selecciónalo desde tu equipo
        </p>
        <p className="mt-1 text-xs text-slate-400">
          Formatos permitidos: .md, .txt, .csv (hasta 5 MB, codificación UTF-8)
        </p>
        <input
          ref={fileInputRef}
          type="file"
          accept=".md,.txt,.csv"
          onChange={(e) => {
            handleFileSelection(e.target.files?.[0]);
            e.target.value = "";
          }}
          className="hidden"
          aria-label="Seleccionar archivo del manual"
        />
        <button
          type="button"
          disabled={uploadMutation.isPending}
          onClick={() => fileInputRef.current?.click()}
          className="mt-4 rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-amber-400 disabled:opacity-50"
        >
          {uploadMutation.isPending ? "Subiendo e indexando..." : "Subir documento"}
        </button>

        {uploadError && (
          <div className="mt-4 flex items-center gap-2 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{uploadError}</span>
          </div>
        )}
      </div>

      {isLoading ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-8 text-center text-sm text-slate-400">
          Cargando documentos del manual...
        </div>
      ) : isError ? (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-300">
          {error instanceof Error ? error.message : "No se pudieron cargar los documentos."}
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Archivo</th>
                <th className="px-4 py-3">Formato</th>
                <th className="px-4 py-3">Fragmentos</th>
                <th className="px-4 py-3">Estado</th>
                <th className="px-4 py-3">Última actualización</th>
                <th className="px-4 py-3 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {documents.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-xs text-slate-500">
                    No hay documentos registrados en el manual.
                  </td>
                </tr>
              ) : (
                documents.map((doc) => (
                  <tr key={doc.doc_id} className="hover:bg-slate-800/40">
                    <td className="px-4 py-3 font-medium text-white">
                      <div className="flex items-center gap-2">
                        <FileText className="h-4 w-4 text-slate-400" />
                        <span>{doc.filename}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 uppercase text-xs text-slate-300">{doc.file_type}</td>
                    <td className="px-4 py-3 text-slate-300">{doc.chunk_count}</td>
                    <td className="px-4 py-3">
                      {doc.status === "indexed" ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Indexado
                        </span>
                      ) : (
                        <span
                          title={doc.error_message ?? "Error de sincronización"}
                          className="inline-flex items-center gap-1 rounded-full bg-red-500/15 px-2.5 py-0.5 text-xs font-medium text-red-300"
                        >
                          <AlertCircle className="h-3.5 w-3.5" />
                          Error
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400">
                      {new Date(doc.updated_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => void openEditor(doc)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-700"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                          Editar
                        </button>
                        <button
                          type="button"
                          onClick={() => setPendingDelete(doc)}
                          className="inline-flex items-center gap-1 rounded-lg border border-red-500/30 bg-red-500/10 px-2.5 py-1 text-xs font-medium text-red-300 hover:bg-red-500/20"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Eliminar
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      <DocumentEditorModal
        open={Boolean(editingDoc)}
        filename={editingDoc?.filename ?? ""}
        initialContent={editingDoc?.content ?? ""}
        isSaving={saveMutation.isPending}
        errorMessage={editorError}
        onSave={(newContent) => {
          if (editingDoc) {
            saveMutation.mutate({ docId: editingDoc.doc_id, content: newContent });
          }
        }}
        onClose={() => setEditingDoc(null)}
      />

      <ConfirmModal
        open={Boolean(pendingDelete)}
        title="Eliminar documento del manual"
        description={`¿Seguro que deseas eliminar «${pendingDelete?.filename ?? ""}»? Se borrará el archivo físico, el registro en TinyDB y todos sus vectores en Qdrant.`}
        confirmLabel="Eliminar definitivamente"
        isBusy={deleteMutation.isPending}
        onConfirm={() => {
          if (pendingDelete) {
            deleteMutation.mutate(pendingDelete.doc_id);
          }
        }}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}
