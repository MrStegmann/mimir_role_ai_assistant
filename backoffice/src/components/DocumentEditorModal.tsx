import { useEffect, useState } from "react";
import CodeMirror from "@uiw/react-codemirror";
import { markdown } from "@codemirror/lang-markdown";
import ReactMarkdown from "react-markdown";
import { Eye, Code2, Save, X, AlertCircle } from "lucide-react";
import { ConfirmModal } from "./ConfirmModal";

interface DocumentEditorModalProps {
  open: boolean;
  filename: string;
  initialContent: string;
  isSaving: boolean;
  errorMessage?: string | null;
  onSave: (newContent: string) => void;
  onClose: () => void;
}

export function DocumentEditorModal({
  open,
  filename,
  initialContent,
  isSaving,
  errorMessage,
  onSave,
  onClose,
}: DocumentEditorModalProps) {
  const [content, setContent] = useState(initialContent);
  const [viewMode, setViewMode] = useState<"edit" | "preview">("edit");
  const [showDiscardConfirm, setShowDiscardConfirm] = useState(false);

  useEffect(() => {
    setContent(initialContent);
    setViewMode("edit");
    setShowDiscardConfirm(false);
  }, [initialContent, filename, open]);

  const isDirty = content !== initialContent;

  useEffect(() => {
    if (!open || !isDirty) return;
    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [open, isDirty]);

  if (!open) return null;

  const handleRequestClose = () => {
    if (isDirty) {
      setShowDiscardConfirm(true);
    } else {
      onClose();
    }
  };

  return (
    <div
      className="fixed inset-0 z-40 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="editor-modal-title"
    >
      <div className="flex h-[85vh] w-full max-w-5xl flex-col rounded-xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-5 py-3.5">
          <div className="flex items-center gap-3">
            <h2 id="editor-modal-title" className="text-base font-semibold text-white">
              {filename}
            </h2>
            {isDirty && (
              <span className="rounded-full bg-amber-500/20 px-2.5 py-0.5 text-xs font-medium text-amber-300">
                Cambios sin guardar
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <div className="flex rounded-lg border border-slate-700 bg-slate-800 p-0.5">
              <button
                type="button"
                onClick={() => setViewMode("edit")}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition ${
                  viewMode === "edit"
                    ? "bg-slate-700 text-white"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Code2 className="h-3.5 w-3.5" />
                Editar
              </button>
              <button
                type="button"
                onClick={() => setViewMode("preview")}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition ${
                  viewMode === "preview"
                    ? "bg-slate-700 text-white"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Eye className="h-3.5 w-3.5" />
                Vista previa
              </button>
            </div>

            <button
              type="button"
              disabled={isSaving || !isDirty}
              onClick={() => onSave(content)}
              className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {isSaving ? "Reindexando..." : "Guardar y reindexar"}
            </button>

            <button
              type="button"
              onClick={handleRequestClose}
              aria-label="Cerrar editor"
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {errorMessage && (
          <div className="mx-5 mt-3 flex items-center gap-2 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{errorMessage}</span>
          </div>
        )}

        <div className="min-h-0 flex-1 overflow-auto p-5">
          {viewMode === "edit" ? (
            <div className="h-full overflow-hidden rounded-lg border border-slate-700">
              <CodeMirror
                value={content}
                height="100%"
                theme="dark"
                extensions={[markdown()]}
                onChange={(val) => setContent(val)}
                className="h-full text-sm"
              />
            </div>
          ) : (
            <div className="prose prose-invert max-w-none rounded-lg border border-slate-800 bg-slate-950/60 p-6 text-sm leading-relaxed text-slate-200">
              <ReactMarkdown>{content}</ReactMarkdown>
            </div>
          )}
        </div>
      </div>

      <ConfirmModal
        open={showDiscardConfirm}
        title="Descartar cambios sin guardar"
        description="Tienes cambios sin guardar en este documento. Si sales ahora, se perderán."
        confirmLabel="Descartar cambios"
        cancelLabel="Seguir editando"
        onConfirm={() => {
          setShowDiscardConfirm(false);
          onClose();
        }}
        onCancel={() => setShowDiscardConfirm(false)}
      />
    </div>
  );
}
