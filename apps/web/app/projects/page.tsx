"use client";

import React, { useEffect, useState } from "react";
import { FolderKanban, Plus, Trash2 } from "lucide-react";
import { echoApi, ProjectItem } from "@/services/api";
import { EchoLogo } from "@/components/brand/EchoLogo";
import { Badge, Button, Card, Input, Textarea } from "@/components/ui/primitives";

const COLORS = ["#38bdf8", "#6366f1", "#22c55e", "#f59e0b", "#94a3b8"];

export default function ProjectsPage() {
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [color, setColor] = useState(COLORS[0]);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setProjects(await echoApi.listProjects());
  };

  useEffect(() => {
    let active = true;
    echoApi
      .listProjects()
      .then((res) => {
        if (active) setProjects(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || creating) return;
    setError(null);
    setCreating(true);
    try {
      await echoApi.createProject({ name, description, color });
      setName("");
      setDescription("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create project.");
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Projects</h1>
        <p className="text-sm text-[var(--echo-fg-muted)]">
          Group conversations, tasks, files, and project memory into persistent workspaces.
        </p>
      </div>

      <Card className="p-5">
        <form onSubmit={handleCreate} className="space-y-3">
          <div className="flex flex-wrap gap-3">
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Project name (e.g. ECHO Launch Website)"
              className="flex-1 min-w-[220px]"
              required
            />
            <div className="flex items-center gap-1.5">
              {COLORS.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setColor(c)}
                  className={`h-7 w-7 rounded-full border-2 cursor-pointer transition-transform ${
                    color === c
                      ? "border-[var(--echo-fg)] ring-2 ring-[var(--echo-accent)] scale-110"
                      : "border-transparent"
                  }`}
                  style={{ backgroundColor: c }}
                />
              ))}
            </div>
            <Button type="submit" disabled={creating || !name.trim()}>
              <Plus className="h-4 w-4" /> {creating ? "Creating..." : "Create Project"}
            </Button>
          </div>
          {error && <p className="text-xs text-[var(--echo-danger)]">{error}</p>}
          <Textarea
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Brief project goal or context summary..."
          />
        </form>
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        {projects.length === 0 ? (
          <Card className="md:col-span-2 flex flex-col items-center gap-2.5 p-8 text-center text-sm text-[var(--echo-fg-muted)]">
            <EchoLogo variant="mark" size={32} />
            <p>No projects yet. Create one above to keep ECHO&apos;s context sharp.</p>
          </Card>
        ) : (
          projects.map((p) => (
            <Card key={p.id} className="p-5 space-y-3">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <span
                    className="flex h-8 w-8 items-center justify-center rounded-xl text-white"
                    style={{ backgroundColor: p.color }}
                  >
                    <FolderKanban className="h-4 w-4" />
                  </span>
                  <div>
                    <h2 className="text-sm font-semibold">{p.name}</h2>
                    <span className="text-[11px] text-[var(--echo-fg-muted)]">
                      Updated {new Date(p.updated_at).toLocaleDateString()}
                    </span>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge tone="default">{p.status}</Badge>
                  <button
                    onClick={async () => {
                      setError(null);
                      try {
                        await echoApi.deleteProject(p.id);
                        await load();
                      } catch (err) {
                        setError(err instanceof Error ? err.message : "Could not delete project.");
                      }
                    }}
                    className="text-[var(--echo-fg-muted)] hover:text-[var(--echo-danger)] cursor-pointer"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
              {p.description && (
                <p className="text-xs text-[var(--echo-fg-muted)] leading-relaxed">
                  {p.description}
                </p>
              )}
            </Card>
          ))
        )}
      </div>
    </div>
  );
}
