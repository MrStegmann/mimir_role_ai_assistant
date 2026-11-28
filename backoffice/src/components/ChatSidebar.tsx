import { useState } from "react";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  MessageSquarePlus,
  MoreVertical,
  Pencil,
  Trash2,
  X,
} from "lucide-react";
import { AdminSession } from "../api/chat";
import { ConfirmModal } from "./ConfirmModal";

interface ChatSidebarProps {
  sessions: AdminSession[];
  activeSessionId: string | null;
  isCreating: boolean;
  onSelectSession: (sessionId: string) => void;
  onCreateSession: () => void;
  onRenameSession: (sessionId: string, newTitle: string) => Promise<void>;
  onDeleteSession: (sessionId: string) => Promise<void>;
}

export function ChatSidebar({
  sessions,
  activeSessionId,
  isCreating,
  onSelectSession,
  onCreateSession,
  onRenameSession,
  onDeleteSession,
}: ChatSidebarProps) {
  const [collapsed, setCollapsed] = useState(false);
  const [menuOpenId, setMenuOpenId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState("");
  const [renameError, setRenameError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<AdminSession | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const startRename = (session: AdminSession) => {
    setMenuOpenId(null);
    setEditingId(session.session_id);
    setDraftTitle(session.title);
    setRenameError(null);
  };

  const submitRename = async (sessionId: string) => {
    const trimmed = draftTitle.trim();
    if (!trimmed) {
      setRenameError("El título no puede estar vacío.");
      return;
    }
    try {
      await onRenameSession(sessionId, trimmed);
      setEditingId(null);
      setRenameError(null);
    } catch (err) {
      setRenameError(err instanceof Error ? err.message : "No se pudo renombrar.");
    }
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    setIsDeleting(true);
    try {
      await onDeleteSession(pendingDelete.session_id);
      setPendingDelete(null);
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <>
      <aside
        className={`flex flex-col border-r border-slate-800 bg-slate-900/70 transition-all ${
          collapsed ? "w-14" : "w-72"
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-800 p-3">
          {!collapsed && (
            <button
              type="button"
              disabled={isCreating}
              onClick={onCreateSession}
              className="flex flex-1 items-center justify-center gap-2 rounded-lg bg-amber-500 px-3 py-2 text-xs font-semibold text-slate-950 transition hover:bg-amber-400 disabled:opacity-50"
            >
              <MessageSquarePlus className="h-4 w-4" />
              {isCreating ? "Creando..." : "Nueva sesión"}
            </button>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((prev) => !prev)}
            aria-label={collapsed ? "Expandir barra lateral" : "Colapsar barra lateral"}
            className="ml-1 rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        {!collapsed && (
          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {sessions.length === 0 ? (
              <p className="px-2 py-4 text-center text-xs text-slate-500">
                No hay sesiones todavía. Pulsa «Nueva sesión» para empezar.
              </p>
            ) : (
              sessions.map((session) => {
                const isActive = session.session_id === activeSessionId;
                const isEditing = editingId === session.session_id;

                return (
                  <div
                    key={session.session_id}
                    className={`group relative rounded-lg transition ${
                      isActive ? "bg-slate-800 text-white" : "text-slate-300 hover:bg-slate-800/60"
                    }`}
                  >
                    {isEditing ? (
                      <div className="p-2 space-y-1">
                        <div className="flex items-center gap-1">
                          <input
                            type="text"
                            value={draftTitle}
                            onChange={(e) => setDraftTitle(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") void submitRename(session.session_id);
                              if (e.key === "Escape") setEditingId(null);
                            }}
                            aria-label="Nuevo título de sesión"
                            className="w-full rounded border border-slate-600 bg-slate-950 px-2 py-1 text-xs text-white focus:border-amber-500 focus:outline-none"
                            autoFocus
                          />
                          <button
                            type="button"
                            onClick={() => void submitRename(session.session_id)}
                            aria-label="Guardar título"
                            className="rounded p-1 text-emerald-400 hover:bg-slate-700"
                          >
                            <Check className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingId(null)}
                            aria-label="Cancelar renombrado"
                            className="rounded p-1 text-slate-400 hover:bg-slate-700"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        </div>
                        {renameError && <p className="text-[11px] text-red-400">{renameError}</p>}
                      </div>
                    ) : (
                      <div className="flex items-center">
                        <button
                          type="button"
                          onClick={() => onSelectSession(session.session_id)}
                          className="flex-1 truncate px-3 py-2.5 text-left text-xs font-medium"
                        >
                          {session.title}
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            setMenuOpenId((cur) =>
                              cur === session.session_id ? null : session.session_id
                            )
                          }
                          aria-label={`Opciones de ${session.title}`}
                          className="mr-1 rounded p-1.5 text-slate-400 opacity-80 hover:bg-slate-700 hover:text-white group-hover:opacity-100"
                        >
                          <MoreVertical className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    )}

                    {menuOpenId === session.session_id && (
                      <div className="absolute right-2 top-9 z-20 w-36 rounded-lg border border-slate-700 bg-slate-900 py-1 shadow-xl">
                        <button
                          type="button"
                          onClick={() => startRename(session)}
                          className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs text-slate-200 hover:bg-slate-800"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                          Renombrar
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setMenuOpenId(null);
                            setPendingDelete(session);
                          }}
                          className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs text-red-400 hover:bg-slate-800"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Eliminar
                        </button>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        )}
      </aside>

      <ConfirmModal
        open={Boolean(pendingDelete)}
        title="Eliminar sesión de chat"
        description={`¿Seguro que deseas eliminar «${pendingDelete?.title ?? ""}» y todo su historial? Esta acción no se puede deshacer.`}
        confirmLabel="Eliminar sesión"
        isBusy={isDeleting}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setPendingDelete(null)}
      />
    </>
  );
}
