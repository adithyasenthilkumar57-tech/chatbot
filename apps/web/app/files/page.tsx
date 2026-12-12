"use client";

import React, { useEffect, useRef, useState } from "react";
import { Download, FileText, ShieldCheck, Trash2, Upload } from "lucide-react";
import { echoApi, getApiBaseUrl, getSessionToken } from "@/services/api";
import { Badge, Button, Card } from "@/components/ui/primitives";

export default function FilesPage() {
  const [attachments, setAttachments] = useState<
    Array<{
      id: string;
      filename: string;
      content_type: string;
      size_bytes: number;
      sha256: string;
      is_untrusted_source: boolean;
      created_at: string;
    }>
  >([]);
  const [workspaceFiles, setWorkspaceFiles] = useState<
    Array<{ filename: string; size_bytes: number }>
  >([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const load = async () => {
    const res = await echoApi.listFiles();
    setAttachments(res.attachments);
    setWorkspaceFiles(res.workspace_files);
  };

  useEffect(() => {
    let active = true;
    echoApi
      .listFiles()
      .then((res) => {
        if (!active) return;
        setAttachments(res.attachments);
        setWorkspaceFiles(res.workspace_files);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setUploading(true);
    try {
      await echoApi.uploadFile(file);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "File upload failed.");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleDownload = async (id: string, filename: string) => {
    setError(null);
    try {
      const token = getSessionToken();
      const res = await fetch(`${getApiBaseUrl()}/api/v1/files/${id}/download`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        credentials: "include",
      });
      if (!res.ok) {
        setError(`Could not download '${filename}' (${res.status}).`);
        return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "File download failed.");
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Files & Isolated Sandbox</h1>
          <p className="text-sm text-[var(--echo-fg-muted)]">
            Every uploaded document is SHA-256 verified, user-isolated, and sanitized against prompt injection.
          </p>
        </div>
        <div>
          <input ref={inputRef} type="file" className="hidden" onChange={handleUpload} />
          <Button onClick={() => inputRef.current?.click()} disabled={uploading}>
            <Upload className="h-4 w-4" /> {uploading ? "Uploading..." : "Upload File"}
          </Button>
        </div>
      </div>

      {error && (
        <Card className="border-[var(--echo-danger)]/35 bg-[var(--echo-danger)]/10 p-3.5 text-xs text-[var(--echo-danger)]">
          {error}
        </Card>
      )}

      <Card className="flex items-center gap-3 border-emerald-500/30 bg-emerald-500/10 p-4 text-xs">
        <ShieldCheck className="h-5 w-5 text-emerald-400 shrink-0" />
        <span>
          Untrusted document isolation is active: uploaded text is wrapped in inert{" "}
          <code>&lt;untrusted_data&gt;</code> boundaries before entering Gemini context.
        </span>
      </Card>

      <div className="grid gap-6 md:grid-cols-2">
        <Card className="p-5 space-y-4">
          <h2 className="text-sm font-semibold">Uploaded Attachments</h2>
          {attachments.length === 0 ? (
            <p className="py-6 text-xs text-[var(--echo-fg-muted)]">
              No uploaded files yet.
            </p>
          ) : (
            <div className="space-y-2.5">
              {attachments.map((f) => (
                <div
                  key={f.id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/65 p-3"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <FileText className="h-4 w-4 text-[var(--echo-accent)] shrink-0" />
                    <div className="min-w-0">
                      <div className="truncate text-xs font-medium">{f.filename}</div>
                      <div className="text-[10px] font-mono text-[var(--echo-fg-muted)]">
                        {(f.size_bytes / 1024).toFixed(1)} KB · {f.sha256.slice(0, 12)}…
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Button
                      size="icon"
                      variant="ghost"
                      onClick={() => handleDownload(f.id, f.filename)}
                      title="Download"
                    >
                      <Download className="h-3.5 w-3.5" />
                    </Button>
                    <Button
                      size="icon"
                      variant="ghost"
                      onClick={async () => {
                        setError(null);
                        try {
                          await echoApi.deleteFile(f.id);
                          await load();
                        } catch (err) {
                          setError(err instanceof Error ? err.message : "Could not delete file.");
                        }
                      }}
                      title="Delete"
                    >
                      <Trash2 className="h-3.5 w-3.5 text-rose-400" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5 space-y-4">
          <h2 className="text-sm font-semibold">Sandboxed Assistant Workspace Files</h2>
          {workspaceFiles.length === 0 ? (
            <p className="py-6 text-xs text-[var(--echo-fg-muted)]">
              Files created by ECHO under Execute Mode (with your approval) appear here.
            </p>
          ) : (
            <div className="space-y-2">
              {workspaceFiles.map((wf) => (
                <div
                  key={wf.filename}
                  className="flex items-center justify-between rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/65 px-3 py-2 text-xs"
                >
                  <span className="font-mono truncate">{wf.filename}</span>
                  <Badge>{wf.size_bytes} B</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
