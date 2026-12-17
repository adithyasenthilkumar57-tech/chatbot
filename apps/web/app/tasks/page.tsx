"use client";

import React, { useEffect, useState } from "react";
import { Bell, Check, CheckCircle2, Circle, Clock, Plus, Trash2 } from "lucide-react";
import { echoApi, ProjectItem, ReminderItem, TaskItem } from "@/services/api";
import { EchoLogo } from "@/components/brand/EchoLogo";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";

export default function TasksPage() {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [summary, setSummary] = useState<{
    open_count: number;
    completed_count: number;
    urgent_count: number;
    upcoming_reminders: number;
  } | null>(null);

  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState<TaskItem["priority"]>("medium");
  const [category, setCategory] = useState("general");
  const [projectId, setProjectId] = useState("");
  const [dueAt, setDueAt] = useState("");

  const [remTitle, setRemTitle] = useState("");
  const [remAt, setRemAt] = useState("");

  const loadAll = async () => {
    const [t, r, p, s] = await Promise.all([
      echoApi.listTasks(),
      echoApi.listReminders(),
      echoApi.listProjects(),
      echoApi.dailySummary(),
    ]);
    setTasks(t);
    setReminders(r);
    setProjects(p);
    setSummary(s);
  };

  useEffect(() => {
    let active = true;
    Promise.all([
      echoApi.listTasks(),
      echoApi.listReminders(),
      echoApi.listProjects(),
      echoApi.dailySummary(),
    ])
      .then(([t, r, p, s]) => {
        if (!active) return;
        setTasks(t);
        setReminders(r);
        setProjects(p);
        setSummary(s);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const [busyTask, setBusyTask] = useState(false);
  const [busyReminder, setBusyReminder] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || busyTask) return;
    setError(null);
    let parsedDue: string | null = null;
    if (dueAt) {
      const d = new Date(dueAt);
      if (Number.isNaN(d.getTime())) {
        setError("Enter a valid due date/time.");
        return;
      }
      parsedDue = d.toISOString();
    }
    setBusyTask(true);
    try {
      await echoApi.createTask({
        title,
        priority,
        category,
        project_id: projectId || null,
        due_at: parsedDue,
      });
      setTitle("");
      setDueAt("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create task.");
    } finally {
      setBusyTask(false);
    }
  };

  const handleCreateReminder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!remTitle.trim() || !remAt || busyReminder) return;
    setError(null);
    const d = new Date(remAt);
    if (Number.isNaN(d.getTime())) {
      setError("Enter a valid reminder date/time.");
      return;
    }
    setBusyReminder(true);
    try {
      await echoApi.createReminder({
        title: remTitle,
        remind_at: d.toISOString(),
        confirmed_by_user: true,
      });
      setRemTitle("");
      setRemAt("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not schedule reminder.");
    } finally {
      setBusyReminder(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Tasks & Reminders</h1>
          <p className="text-sm text-[var(--echo-fg-muted)]">
            Organize daily priorities, project tasks, and user-confirmed reminders.
          </p>
        </div>

        {summary && (
          <div className="flex flex-wrap gap-2">
            <Badge tone="default">{summary.open_count} Open</Badge>
            <Badge tone="success">{summary.completed_count} Completed</Badge>
            <Badge tone="danger">{summary.urgent_count} High Priority</Badge>
            <Badge tone="accent">{summary.upcoming_reminders} Reminders</Badge>
          </div>
        )}
      </div>

      {error && (
        <div className="rounded-md border border-[var(--echo-danger)]/35 bg-[var(--echo-danger)]/10 px-3 py-2 text-xs text-[var(--echo-danger)]">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.3fr_0.9fr]">
        {/* Tasks Column */}
        <Card className="p-5 space-y-5">
          <h2 className="text-sm font-semibold">Task Board</h2>
          <form onSubmit={handleCreateTask} className="grid gap-2.5 sm:grid-cols-2">
            <Input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="New task title..."
              className="sm:col-span-2"
              required
            />
            <select
              value={priority}
              onChange={(e) => setPriority(e.target.value as TaskItem["priority"])}
              className="h-10 rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
            >
              <option value="low">Low Priority</option>
              <option value="medium">Medium Priority</option>
              <option value="high">High Priority</option>
              <option value="urgent">Urgent</option>
            </select>
            <select
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              className="h-10 rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)] px-3 text-xs"
            >
              <option value="">No linked project</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <Input
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="Category (e.g. engineering)"
            />
            <div className="flex gap-2">
              <Input
                type="datetime-local"
                value={dueAt}
                onChange={(e) => setDueAt(e.target.value)}
                className="min-w-0 flex-1 text-xs"
              />
              <Button type="submit" disabled={busyTask || !title.trim()} className="shrink-0">
                <Plus className="h-4 w-4" /> Add
              </Button>
            </div>
          </form>

          <div className="space-y-2">
            {tasks.length === 0 ? (
              <div className="flex flex-col items-center gap-2 py-6 text-center text-xs text-[var(--echo-fg-muted)]">
                <EchoLogo variant="mark" size={28} />
                <p>No tasks created yet.</p>
              </div>
            ) : (
              tasks.map((t) => {
                const done = t.status === "completed";
                return (
                  <div
                    key={t.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/65 px-3.5 py-2.5"
                  >
                    <button
                      onClick={async () => {
                        setError(null);
                        try {
                          await echoApi.updateTask(t.id, {
                            status: done ? "todo" : "completed",
                          });
                          await loadAll();
                        } catch (err) {
                          setError(err instanceof Error ? err.message : "Could not update task.");
                        }
                      }}
                      className="flex items-center gap-3 text-left flex-1 min-w-0 cursor-pointer"
                    >
                      {done ? (
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                      ) : (
                        <Circle className="h-4 w-4 shrink-0 text-[var(--echo-fg-muted)]" />
                      )}
                      <div className="min-w-0">
                        <div className={`text-sm font-medium truncate ${done ? "line-through text-[var(--echo-fg-muted)]" : ""}`}>
                          {t.title}
                        </div>
                        <div className="text-[11px] text-[var(--echo-fg-muted)]">
                          {t.category}
                          {t.due_at ? ` · Due ${new Date(t.due_at).toLocaleString()}` : ""}
                        </div>
                      </div>
                    </button>
                    <div className="flex items-center gap-2 shrink-0">
                      <Badge tone={t.priority === "urgent" || t.priority === "high" ? "danger" : "default"}>
                        {t.priority}
                      </Badge>
                      <button
                        onClick={async () => {
                          setError(null);
                          try {
                            await echoApi.deleteTask(t.id);
                            await loadAll();
                          } catch (err) {
                            setError(err instanceof Error ? err.message : "Could not delete task.");
                          }
                        }}
                        className="text-[var(--echo-fg-muted)] hover:text-[var(--echo-danger)] cursor-pointer"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </Card>

        {/* Reminders Column */}
        <Card className="p-5 space-y-5">
          <div className="flex items-center gap-2">
            <Bell className="h-4 w-4 text-[var(--echo-accent)]" />
            <h2 className="text-sm font-semibold">Reminders (Schedule Confirmed)</h2>
          </div>

          <form onSubmit={handleCreateReminder} className="space-y-2.5">
            <Input
              value={remTitle}
              onChange={(e) => setRemTitle(e.target.value)}
              placeholder="Remind me to..."
              required
            />
            <div className="flex gap-2">
              <Input
                type="datetime-local"
                value={remAt}
                onChange={(e) => setRemAt(e.target.value)}
                className="min-w-0 flex-1 text-xs"
                required
              />
              <Button type="submit" disabled={busyReminder || !remTitle.trim() || !remAt} className="shrink-0">
                Schedule
              </Button>
            </div>
          </form>

          <div className="space-y-2.5">
            {reminders.length === 0 ? (
              <p className="py-6 text-center text-xs text-[var(--echo-fg-muted)]">
                No reminders scheduled. When asking ECHO by chat or voice, ambiguous dates ask for confirmation first.
              </p>
            ) : (
              reminders.map((r) => (
                <div
                  key={r.id}
                  className="rounded-xl border border-[var(--echo-border)] bg-[var(--echo-bg-elevated)]/65 p-3 space-y-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="text-sm font-medium">{r.title}</div>
                    <Badge tone={r.confirmed_by_user ? "success" : "warning"}>
                      {r.status}
                    </Badge>
                  </div>
                  <div className="flex items-center justify-between text-[11px] text-[var(--echo-fg-muted)]">
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3" /> {new Date(r.remind_at).toLocaleString()}
                    </span>
                    {!r.confirmed_by_user && (
                      <Button
                        size="sm"
                        onClick={async () => {
                          setError(null);
                          try {
                            await echoApi.confirmReminder(r.id);
                            await loadAll();
                          } catch (err) {
                            setError(err instanceof Error ? err.message : "Could not confirm reminder.");
                          }
                        }}
                      >
                        <Check className="h-3 w-3" /> Confirm
                      </Button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
