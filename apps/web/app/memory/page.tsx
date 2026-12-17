"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Brain, Download, Pause, Play, Plus, Search, ShieldCheck, Trash2 } from "lucide-react";
import { useEcho } from "@/hooks/EchoProvider";
import { echoApi, MemoryItem } from "@/services/api";
import { EchoLogo } from "@/components/brand/EchoLogo";
import { Badge, Button, Card, Input, Textarea } from "@/components/ui/primitives";

const CATEGORIES: Array<{ id: MemoryItem["category"]; label: string }> = [
  { id: "preference", label: "User Preferences" },
  { id: "profile", label: "Personal Profile" },
  { id: "project", label: "Project Memory" },
  { id: "conversation", label: "Conversation Memory" },
  { id: "task", label: "Task History" },
  { id: "custom_instruction", label: "Custom Instructions" },
];

export default function MemoryPage() {
  const { settings, refreshAll } = useEcho();
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [query, setQuery] = useState("");
  const [newCategory, setNewCategory] = useState<MemoryItem["category"]>("preference");
  const [newTitle, setNewTitle] = useState("");
  const [newContent, setNewContent] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadMemories = useCallback(async () => {
    const list = await echoApi.listMemories(categoryFilter || undefined, query || undefined);
    setMemories(list);
  }, [categoryFilter, query]);

  useEffect(() => {
    let active = true;
    echoApi
      .listMemories(categoryFilter || undefined, query || undefined)
      .then((list) => {
        if (active) setMemories(list);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [categoryFilter, query]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await echoApi.createMemory({
        category: newCategory,
        title: newTitle,
        content: newContent,
      });
      setNewTitle("");
      setNewContent("");
      await loadMemories();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save memory.");
    }
  };

  const handleExport = async () => {
    setError(null);
    try {
      const data = await echoApi.exportData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `echo-data-export-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not export memory data.");
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">User-Controlled Memory</h1>
          <p className="text-sm text-[var(--echo-fg-muted)]">
            Inspect, edit, pause, search, or erase what ECHO remembers across six structured categories.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            variant={settings?.memory_paused ? "primary" : "secondary"}
            size="sm"
            onClick={async () => {
              setError(null);
              try {
                await echoApi.toggleMemoryPause(!settings?.memory_paused);
                await refreshAll();
              } catch (err) {
                setError(err instanceof Error ? err.message : "Could not update memory pause state.");
              }
            }}
          >
            {settings?.memory_paused ? (
              <>
                <Play className="h-3.5 w-3.5" /> Resume Memory
              </>
            ) : (
              <>
                <Pause className="h-3.5 w-3.5" /> Pause Memory
              </>
            )}
          </Button>
          <Button size="sm" variant="secondary" onClick={handleExport}>
            <Download className="h-3.5 w-3.5" /> Export Data
          </Button>
          <Button
            size="sm"
            variant="danger"
            onClick={async () => {
              setError(null);
              try {
                await echoApi.clearMemories();
                await loadMemories();
              } catch (err) {
                setError(err instanceof Error ? err.message : "Could not clear memories.");
              }
            }}
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear All
          </Button>
        </div>
      </div>

      <Card className="flex items-center gap-3 border-[var(--echo-border-strong)] bg-[var(--echo-bg-subtle)] p-4 text-xs">
        <ShieldCheck className="h-5 w-5 text-[var(--echo-accent)] shrink-0" />
        <span>
          Privacy protection: ECHO never silently monitors behavior and automatically blocks storing passwords, API keys, or private credentials inside memory.
        </span>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Brain className="h-4 w-4 text-[var(--echo-accent)]" />
            <span>Add Approved Memory</span>
          </div>
          <form onSubmit={handleAdd} className="space-y-3">
            <select
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value as MemoryItem["category"])}
              className="h-10 w-full rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
            >
              {CATEGORIES.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
            <Input
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Memory title (e.g. Coding stack)"
              required
            />
            <Textarea
              rows={3}
              value={newContent}
              onChange={(e) => setNewContent(e.target.value)}
              placeholder="What should ECHO remember?"
              required
            />
            {error && <p className="text-xs text-rose-400">{error}</p>}
            <Button type="submit" className="w-full">
              <Plus className="h-4 w-4" /> Save Memory
            </Button>
          </form>
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex flex-wrap gap-2">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="absolute left-3 top-3 h-4 w-4 text-[var(--echo-fg-muted)]" />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search saved memories..."
                className="pl-9"
              />
            </div>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="h-10 rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
            >
              <option value="">All Categories</option>
              {CATEGORIES.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-2.5">
            {memories.length === 0 ? (
              <div className="flex flex-col items-center gap-2 py-8 text-center text-xs text-[var(--echo-fg-muted)]">
                <EchoLogo variant="mark" size={28} />
                <p>No memories match your filter yet.</p>
              </div>
            ) : (
              memories.map((m) => (
                <div
                  key={m.id}
                  className="rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/65 p-3.5 space-y-1.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium">{m.title}</span>
                      <Badge tone="default">{m.category}</Badge>
                      {m.is_paused && <Badge tone="warning">Paused</Badge>}
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          setError(null);
                          try {
                            await echoApi.updateMemory(m.id, { is_paused: !m.is_paused });
                            await loadMemories();
                          } catch (err) {
                            setError(err instanceof Error ? err.message : "Could not update memory.");
                          }
                        }}
                      >
                        {m.is_paused ? "Resume" : "Pause"}
                      </Button>
                      <Button
                        size="icon"
                        variant="ghost"
                        onClick={async () => {
                          setError(null);
                          try {
                            await echoApi.deleteMemory(m.id);
                            await loadMemories();
                          } catch (err) {
                            setError(err instanceof Error ? err.message : "Could not delete memory.");
                          }
                        }}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-rose-400" />
                      </Button>
                    </div>
                  </div>
                  <p className="text-xs text-[var(--echo-fg-muted)] leading-relaxed">
                    {m.content}
                  </p>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
