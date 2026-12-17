"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  Download,
  FileSpreadsheet,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import { echoApi, fetchWithEchoAuth } from "@/services/api";
import { EchoLogo } from "@/components/brand/EchoLogo";
import { Badge, Button, Card, Input, Textarea } from "@/components/ui/primitives";

type SourceItem = Awaited<ReturnType<typeof echoApi.listKnowledgeSources>>["sources"][number];

export default function KnowledgeBasePage() {
  const [sources, setSources] = useState<SourceItem[]>([]);
  const [oauthStatus, setOauthStatus] = useState<{
    oauth_configured: boolean;
    setup_instructions: string;
  } | null>(null);

  const [sheetUrl, setSheetUrl] = useState("");
  const [sheetName, setSheetName] = useState("");
  const [datasetTitle, setDatasetTitle] = useState("");
  const [datasetText, setDatasetText] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [searchHits, setSearchHits] = useState<
    Array<{ source_name: string; category: string; title?: string | null; content: string; score: number }>
  >([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadSources = useCallback(async () => {
    const [srcRes, oauthRes] = await Promise.all([
      echoApi.listKnowledgeSources(),
      echoApi.getGoogleOAuthStatus(),
    ]);
    setSources(srcRes.sources);
    setOauthStatus(oauthRes);
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      echoApi.listKnowledgeSources(),
      echoApi.getGoogleOAuthStatus(),
    ])
      .then(([srcRes, oauthRes]) => {
        if (!active) return;
        setSources(srcRes.sources);
        setOauthStatus(oauthRes);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const handleSyncSheet = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sheetUrl.trim()) return;
    setBusy(true);
    setNotice(null);
    try {
      await echoApi.syncGoogleSheet(sheetUrl.trim(), sheetName.trim() || undefined);
      setSheetUrl("");
      setSheetName("");
      await loadSources();
      setNotice("Google Sheet synced into ECHO's RAG Knowledge Base.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to sync Google Sheet.");
    } finally {
      setBusy(false);
    }
  };

  const handleIngestText = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!datasetTitle.trim() || !datasetText.trim()) return;
    setBusy(true);
    setNotice(null);
    try {
      const isCsv = datasetText.includes(",") && datasetText.split("\n").length > 1;
      await echoApi.ingestKnowledgeText(
        datasetTitle.trim(),
        datasetText.trim(),
        isCsv ? "csv" : "document",
        isCsv ? "dataset" : "document"
      );
      setDatasetTitle("");
      setDatasetText("");
      await loadSources();
      setNotice("Dataset indexed into semantic & keyword RAG storage.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Dataset ingestion failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setNotice(null);
    try {
      await echoApi.uploadKnowledgeFile(file, "document");
      await loadSources();
      setNotice(`Indexed '${file.name}' into ECHO Knowledge Base.`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "File indexing failed.");
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setNotice(null);
    try {
      const res = await echoApi.searchKnowledge(searchQuery.trim());
      setSearchHits(res.results);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Knowledge search failed.");
    }
  };

  const handleDownloadJsonl = async () => {
    setNotice(null);
    try {
      const res = await fetchWithEchoAuth("/knowledge/export-finetuning");
      if (!res.ok) {
        setNotice(`Could not export JSONL (${res.status}).`);
        return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "echo-finetuning-dataset.jsonl";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "JSONL export failed.");
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Google Sheets & RAG Knowledge Base</h1>
          <p className="text-sm text-[var(--echo-fg-muted)]">
            Connect spreadsheets, Q&A datasets, PDFs, and notes for retrieval-augmented generation and future open-weight fine-tuning.
          </p>
        </div>
        <Button variant="secondary" onClick={handleDownloadJsonl}>
          <Download className="h-4 w-4" /> Export Fine-Tuning JSONL
        </Button>
      </div>

      {notice && (
        <Card className="border-[var(--echo-accent)]/30 bg-[var(--echo-accent-soft)] p-3.5 text-xs">
          {notice}
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Google Sheets Connector */}
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <FileSpreadsheet className="h-4 w-4 text-[var(--echo-success)]" /> Connect Google Sheet
            </h2>
            <Badge tone={oauthStatus?.oauth_configured ? "success" : "default"}>
              {oauthStatus?.oauth_configured ? "OAuth Configured" : "CSV Link Sync Ready"}
            </Badge>
          </div>
          {oauthStatus && (
            <p className="text-xs text-[var(--echo-fg-muted)]">{oauthStatus.setup_instructions}</p>
          )}
          <form onSubmit={handleSyncSheet} className="space-y-3">
            <Input
              value={sheetUrl}
              onChange={(e) => setSheetUrl(e.target.value)}
              placeholder="Paste Google Sheet URL or Spreadsheet ID..."
              required
            />
            <div className="flex gap-2">
              <Input
                value={sheetName}
                onChange={(e) => setSheetName(e.target.value)}
                placeholder="Optional dataset name (e.g. Study Q&A)"
              />
              <Button type="submit" disabled={busy}>
                Sync Sheet
              </Button>
            </div>
          </form>

          <div className="border-t border-[var(--echo-border)] pt-4 space-y-2">
            <label className="text-xs font-medium text-[var(--echo-fg-muted)] block">
              Upload PDF, CSV, Markdown, or Text Document to RAG Index
            </label>
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-dashed border-[var(--echo-border-strong)] px-4 py-2.5 text-xs font-medium hover:bg-[var(--echo-bg-subtle)]">
              <Upload className="h-4 w-4 text-[var(--echo-accent)]" />
              <span>Choose File (.pdf / .csv / .txt / .md)</span>
              <input
                type="file"
                accept=".pdf,.csv,.txt,.md,.json"
                onChange={handleFileUpload}
                className="hidden"
              />
            </label>
          </div>
        </Card>

        {/* Direct Q&A / Dataset Ingestion */}
        <Card className="p-5 space-y-4">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <BookOpen className="h-4 w-4 text-[var(--echo-accent)]" /> Quick Q&amp;A / CSV Dataset Ingestion
          </h2>
          <form onSubmit={handleIngestText} className="space-y-3">
            <Input
              value={datasetTitle}
              onChange={(e) => setDatasetTitle(e.target.value)}
              placeholder="Source name (e.g. Project Architecture Notes)"
              required
            />
            <Textarea
              rows={5}
              value={datasetText}
              onChange={(e) => setDatasetText(e.target.value)}
              placeholder={"question,answer\nHow is ECHO structured?,Three independent systems: Brain, Body, and Hands."}
              required
            />
            <Button type="submit" disabled={busy}>
              Index Dataset into RAG
            </Button>
          </form>
        </Card>
      </div>

      {/* RAG Search Tester + Connected Sources */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5 space-y-4">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <Search className="h-4 w-4 text-[var(--echo-accent)]" /> Test RAG Retrieval
          </h2>
          <form onSubmit={handleSearch} className="flex gap-2">
            <Input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Ask a question or search keywords..."
            />
            <Button type="submit" variant="secondary">
              Retrieve
            </Button>
          </form>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {searchHits.map((hit, idx) => (
              <div
                key={idx}
                className="rounded-md border border-[var(--echo-border)] p-3 text-xs space-y-1"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[var(--echo-accent)]">{hit.source_name}</span>
                  <Badge tone="default">score {hit.score}</Badge>
                </div>
                <p className="text-[var(--echo-fg-muted)]">{hit.content}</p>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5 space-y-4">
          <h2 className="text-sm font-semibold">Indexed Knowledge Sources ({sources.length})</h2>
          <div className="space-y-2 max-h-72 overflow-y-auto">
            {sources.length === 0 ? (
              <div className="flex items-center gap-2.5 text-xs text-[var(--echo-fg-muted)]">
                <EchoLogo variant="mark" size={24} className="shrink-0" />
                <p>
                  No knowledge sources indexed yet. Connect a Google Sheet, upload a PDF/CSV, or paste a Q&amp;A dataset.
                </p>
              </div>
            ) : (
              sources.map((src) => (
                <div
                  key={src.id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-[var(--echo-border)] px-3.5 py-2.5 text-xs"
                >
                  <div className="min-w-0">
                    <div className="font-semibold truncate">{src.name}</div>
                    <div className="text-[var(--echo-fg-muted)]">
                      {src.source_type} · {src.chunk_count} chunks · {src.sync_status}
                    </div>
                  </div>
                  <Button
                    size="icon"
                    variant="ghost"
                    onClick={async () => {
                      setNotice(null);
                      try {
                        await echoApi.deleteKnowledgeSource(src.id);
                        await loadSources();
                      } catch (err) {
                        setNotice(err instanceof Error ? err.message : "Could not delete source.");
                      }
                    }}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-rose-400" />
                  </Button>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
