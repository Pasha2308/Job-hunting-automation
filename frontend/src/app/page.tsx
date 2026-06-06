"use client";

import { useState, useEffect, useCallback, useRef } from "react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// ══════════════════════════════════════════════════════════════════════
// TYPES
// ══════════════════════════════════════════════════════════════════════

interface Job {
  id: number;
  title: string;
  company: string;
  company_slug: string;
  company_batch: string;
  company_description: string;
  company_logo_url: string;
  location: string;
  salary: string;
  job_type: string;
  role_type: string;
  source_platform: string;
  source_url: string;
  apply_url: string;
  match_score: number | null;
  match_tier: string | null;
  match_reasons: string[];
  concerns: string[];
  personalized_pitch: string;
  status: string;
  scraped_at: string;
}

interface StatusEvent {
  agent: string;
  message: string;
  timestamp: string;
}

interface GrillQuestion {
  key: string;
  question: string;
}

interface GrillData {
  category: string | null;
  label: string;
  questions: GrillQuestion[];
  is_complete: boolean;
}

interface Stats {
  total: number;
  new: number;
  matched: number;
  selected: number;
  applied: number;
  [key: string]: number;
}

// ══════════════════════════════════════════════════════════════════════
// MAIN COMPONENT
// ══════════════════════════════════════════════════════════════════════

export default function Dashboard() {
  const [activeTab, setActiveTab] = useState<"jobs" | "grill" | "tracker">("jobs");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [expandedJob, setExpandedJob] = useState<number | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [statusEvents, setStatusEvents] = useState<StatusEvent[]>([]);
  const [grillData, setGrillData] = useState<GrillData | null>(null);
  const [grillAnswers, setGrillAnswers] = useState<Record<string, string>>({});
  const [applications, setApplications] = useState<any[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const statusRef = useRef<HTMLDivElement>(null);

  // ── Data Fetching ───────────────────────────────────────────────────

  const fetchJobs = useCallback(async () => {
    try {
      const params = new URLSearchParams();
      if (searchQuery) params.set("search", searchQuery);
      if (filterStatus) params.set("status", filterStatus);
      const res = await fetch(`${API}/api/jobs?${params}`);
      const data = await res.json();
      setJobs(data.jobs || []);
    } catch (e) {
      console.error("Failed to fetch jobs:", e);
    }
  }, [searchQuery, filterStatus]);

  const fetchStats = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/jobs/stats`);
      setStats(await res.json());
    } catch (e) {
      console.error("Failed to fetch stats:", e);
    }
  }, []);

  const fetchApplications = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/applications`);
      const data = await res.json();
      setApplications(data.applications || []);
    } catch (e) {
      console.error("Failed to fetch applications:", e);
    }
  }, []);

  const fetchGrill = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/profile/grill`);
      setGrillData(await res.json());
    } catch (e) {
      console.error("Failed to fetch grill data:", e);
    }
  }, []);

  useEffect(() => {
    fetchJobs();
    fetchStats();
    fetchGrill();
    fetchApplications();
  }, [fetchJobs, fetchStats, fetchGrill, fetchApplications]);

  // ── Pipeline Actions ────────────────────────────────────────────────

  const runDiscovery = async () => {
    setIsRunning(true);
    setStatusEvents([]);
    try {
      await fetch(`${API}/api/pipeline/discover`, { method: "POST" });
      pollStatus();
    } catch (e) {
      console.error("Failed to start discovery:", e);
      setIsRunning(false);
    }
  };

  const runApply = async () => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;

    // First mark them as selected
    await fetch(`${API}/api/jobs/select`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(ids),
    });

    setIsRunning(true);
    setStatusEvents([]);
    try {
      await fetch(`${API}/api/pipeline/apply`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job_ids: ids }),
      });
      pollStatus();
    } catch (e) {
      console.error("Failed to start apply:", e);
      setIsRunning(false);
    }
  };

  const pollStatus = () => {
    const interval = setInterval(async () => {
      try {
        const res = await fetch(`${API}/api/pipeline/status`);
        const data = await res.json();
        if (!data.running) {
          clearInterval(interval);
          setIsRunning(false);
          fetchJobs();
          fetchStats();
          fetchApplications();
        }
      } catch {
        // keep polling
      }
    }, 2000);

    // Also connect to SSE for real-time events
    const evtSource = new EventSource(`${API}/api/pipeline/events`);
    evtSource.onmessage = (e) => {
      try {
        const event = JSON.parse(e.data);
        if (event.complete) {
          evtSource.close();
          setIsRunning(false);
          fetchJobs();
          fetchStats();
          fetchApplications();
          return;
        }
        if (event.agent && event.message) {
          setStatusEvents((prev) => [...prev, event]);
          if (statusRef.current) {
            statusRef.current.scrollTop = statusRef.current.scrollHeight;
          }
        }
      } catch {}
    };
    evtSource.onerror = () => {
      evtSource.close();
    };
  };

  // ── Selection ───────────────────────────────────────────────────────

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const selectAll = () => {
    if (selectedIds.size === jobs.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(jobs.map((j) => j.id)));
    }
  };

  // ── Grill-Me ────────────────────────────────────────────────────────

  const submitGrillAnswers = async () => {
    const filledAnswers: Record<string, string> = {};
    for (const [key, val] of Object.entries(grillAnswers)) {
      if (val.trim()) filledAnswers[key] = val.trim();
    }
    if (Object.keys(filledAnswers).length === 0) return;

    try {
      const res = await fetch(`${API}/api/profile/grill`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answers: filledAnswers }),
      });
      const data = await res.json();
      if (data.next) setGrillData(data.next);
      setGrillAnswers({});
    } catch (e) {
      console.error("Failed to submit grill answers:", e);
    }
  };

  // ── Helpers ─────────────────────────────────────────────────────────

  const getScoreClass = (score: number | null) => {
    if (!score) return "score-weak";
    if (score >= 75) return "score-strong";
    if (score >= 55) return "score-good";
    return "score-weak";
  };

  const getBadgeClass = (status: string) => {
    const map: Record<string, string> = {
      matched: "badge-good",
      selected: "badge-selected",
      applied: "badge-applied",
      new: "badge-new",
      rejected: "badge-rejected",
      responded: "badge-strong",
      interviewing: "badge-strong",
      offered: "badge-strong",
    };
    return map[status] || "badge-new";
  };

  // ══════════════════════════════════════════════════════════════════
  // RENDER
  // ══════════════════════════════════════════════════════════════════

  return (
    <div className="app-container">
      {/* Header */}
      <header className="app-header">
        <div className="app-logo">
          <h1>⚡ JobPilot</h1>
          <span className="version">v2.0 • multi-agent</span>
        </div>
        <div className="flex items-center gap-3">
          <button
            className={`btn btn-primary btn-lg run-button ${isRunning ? "running" : ""}`}
            onClick={runDiscovery}
            disabled={isRunning}
            id="run-discovery-btn"
          >
            {isRunning ? (
              <>
                <span className="spinner" /> Running...
              </>
            ) : (
              <>▶ Run Discovery</>
            )}
          </button>
        </div>
      </header>

      {/* Stats Bar */}
      {stats && (
        <div className="stats-grid mb-2 animate-in">
          <div className="stat-item">
            <div className="stat-value">{stats.total || 0}</div>
            <div className="stat-label">Total Jobs</div>
          </div>
          <div className="stat-item">
            <div className="stat-value">{stats.matched || 0}</div>
            <div className="stat-label">Matched</div>
          </div>
          <div className="stat-item">
            <div className="stat-value">{stats.selected || 0}</div>
            <div className="stat-label">Selected</div>
          </div>
          <div className="stat-item">
            <div className="stat-value">{stats.applied || 0}</div>
            <div className="stat-label">Applied</div>
          </div>
          <div className="stat-item">
            <div className="stat-value">{selectedIds.size}</div>
            <div className="stat-label">In Cart</div>
          </div>
        </div>
      )}

      {/* Tab Navigation */}
      <div className="tab-nav mb-2">
        <button
          className={`tab-btn ${activeTab === "jobs" ? "active" : ""}`}
          onClick={() => setActiveTab("jobs")}
        >
          📋 Jobs
        </button>
        <button
          className={`tab-btn ${activeTab === "grill" ? "active" : ""}`}
          onClick={() => { setActiveTab("grill"); fetchGrill(); }}
        >
          🔥 Grill Me
        </button>
        <button
          className={`tab-btn ${activeTab === "tracker" ? "active" : ""}`}
          onClick={() => { setActiveTab("tracker"); fetchApplications(); }}
        >
          📊 Tracker
        </button>
      </div>

      <div className="dashboard-grid">
        {/* Main Content */}
        <div className="main-content">
          {/* ── Jobs Tab ── */}
          {activeTab === "jobs" && (
            <>
              {/* Search & Actions Bar */}
              <div className="card" style={{ padding: "14px 20px" }}>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3" style={{ flex: 1 }}>
                    <input
                      type="text"
                      placeholder="🔍 Search jobs..."
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && fetchJobs()}
                      className="grill-answer-input"
                      style={{ minHeight: "auto", padding: "8px 14px", flex: 1, maxWidth: 320 }}
                      id="search-input"
                    />
                    <select
                      value={filterStatus}
                      onChange={(e) => { setFilterStatus(e.target.value); }}
                      className="grill-answer-input"
                      style={{ minHeight: "auto", padding: "8px 14px", width: "auto", maxWidth: 160 }}
                      id="filter-status"
                    >
                      <option value="">All Status</option>
                      <option value="matched">Matched</option>
                      <option value="selected">Selected</option>
                      <option value="applied">Applied</option>
                      <option value="new">New</option>
                    </select>
                    <button className="btn btn-ghost btn-sm" onClick={fetchJobs}>
                      Refresh
                    </button>
                  </div>
                  <div className="flex items-center gap-2">
                    <button className="btn btn-ghost btn-sm" onClick={selectAll}>
                      {selectedIds.size === jobs.length ? "Deselect All" : "Select All"}
                    </button>
                    {selectedIds.size > 0 && (
                      <button
                        className="btn btn-success btn-sm"
                        onClick={runApply}
                        disabled={isRunning}
                        id="apply-selected-btn"
                      >
                        🚀 Apply ({selectedIds.size})
                      </button>
                    )}
                  </div>
                </div>
              </div>

              {/* Job List */}
              {jobs.length === 0 ? (
                <div className="empty-state">
                  <div className="icon">🔍</div>
                  <p>No jobs yet. Click <strong>Run Discovery</strong> to scout YC startups.</p>
                </div>
              ) : (
                <div className="flex-col gap-2">
                  {jobs.map((job) => (
                    <div
                      key={job.id}
                      className={`job-card animate-in ${selectedIds.has(job.id) ? "selected" : ""}`}
                    >
                      <div
                        className={`job-card-check ${selectedIds.has(job.id) ? "checked" : ""}`}
                        onClick={() => toggleSelect(job.id)}
                      >
                        {selectedIds.has(job.id) && "✓"}
                      </div>
                      <div className={`score-ring ${getScoreClass(job.match_score)}`}>
                        {job.match_score ?? "–"}
                      </div>
                      <div
                        className="job-card-body"
                        onClick={() => setExpandedJob(expandedJob === job.id ? null : job.id)}
                      >
                        <div className="job-card-title">{job.title}</div>
                        <div className="job-card-company">
                          {job.company}
                          {job.company_batch && (
                            <span className="batch">({job.company_batch})</span>
                          )}
                        </div>
                        <div className="job-card-meta">
                          {job.location && <span className="job-card-tag">📍 {job.location.substring(0, 40)}</span>}
                          {job.salary && <span className="job-card-tag">💰 {job.salary}</span>}
                          {job.role_type && <span className="job-card-tag">{job.role_type}</span>}
                          <span className={`badge ${getBadgeClass(job.status)}`}>
                            {job.status}
                          </span>
                        </div>
                        {job.company_description && (
                          <div className="text-xs text-secondary mt-2">
                            {job.company_description}
                          </div>
                        )}

                        {/* Expanded Details */}
                        {expandedJob === job.id && (
                          <div className="mt-4 slide-in">
                            {job.personalized_pitch && (
                              <div className="job-card-pitch">
                                <strong style={{ color: "var(--accent-indigo)", fontSize: 11 }}>
                                  AI PITCH:
                                </strong>
                                <br />
                                {job.personalized_pitch}
                              </div>
                            )}
                            {job.match_reasons.length > 0 && (
                              <div className="mt-2">
                                <span className="text-xs" style={{ color: "var(--accent-emerald)" }}>
                                  ✓ Match Reasons:
                                </span>
                                <ul style={{ paddingLeft: 16, marginTop: 4 }}>
                                  {job.match_reasons.map((r, i) => (
                                    <li key={i} className="text-xs text-secondary">{r}</li>
                                  ))}
                                </ul>
                              </div>
                            )}
                            {job.concerns.length > 0 && (
                              <div className="mt-2">
                                <span className="text-xs" style={{ color: "var(--accent-amber)" }}>
                                  ⚠ Concerns:
                                </span>
                                <ul style={{ paddingLeft: 16, marginTop: 4 }}>
                                  {job.concerns.map((c, i) => (
                                    <li key={i} className="text-xs text-secondary">{c}</li>
                                  ))}
                                </ul>
                              </div>
                            )}
                            <div className="mt-2 flex gap-2">
                              <a
                                href={job.source_url}
                                target="_blank"
                                rel="noopener"
                                className="btn btn-ghost btn-sm"
                              >
                                View on YC →
                              </a>
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}

          {/* ── Grill Me Tab ── */}
          {activeTab === "grill" && (
            <div className="card">
              <div className="card-header">
                <span className="card-title">🔥 Grill Me — Build Your Profile</span>
              </div>
              {grillData?.is_complete ? (
                <div className="empty-state">
                  <div className="icon">✅</div>
                  <p>All questions answered! Your profile is complete.</p>
                </div>
              ) : grillData?.questions ? (
                <div className="grill-chat">
                  <div style={{ marginBottom: 8, color: "var(--accent-indigo)", fontWeight: 600, fontSize: 14 }}>
                    {grillData.label}
                  </div>
                  {grillData.questions.map((q) => (
                    <div key={q.key} className="animate-in">
                      <div className="grill-question">{q.question}</div>
                      <textarea
                        className="grill-answer-input mt-2"
                        placeholder="Your answer..."
                        value={grillAnswers[q.key] || ""}
                        onChange={(e) =>
                          setGrillAnswers((prev) => ({ ...prev, [q.key]: e.target.value }))
                        }
                      />
                    </div>
                  ))}
                  <button
                    className="btn btn-primary mt-2"
                    onClick={submitGrillAnswers}
                    disabled={Object.values(grillAnswers).every((v) => !v.trim())}
                  >
                    Save & Next →
                  </button>
                </div>
              ) : (
                <div className="flex items-center justify-center" style={{ padding: 40 }}>
                  <span className="spinner" />
                </div>
              )}
            </div>
          )}

          {/* ── Tracker Tab ── */}
          {activeTab === "tracker" && (
            <div className="card">
              <div className="card-header">
                <span className="card-title">📊 Application Tracker</span>
                <button className="btn btn-ghost btn-sm" onClick={fetchApplications}>
                  Refresh
                </button>
              </div>
              {applications.length === 0 ? (
                <div className="empty-state">
                  <div className="icon">📬</div>
                  <p>No applications yet. Select jobs and click Apply to get started.</p>
                </div>
              ) : (
                <div className="flex-col gap-2">
                  {applications.map((app: any) => (
                    <div key={app.id} className="job-card">
                      <div className="job-card-body">
                        <div className="job-card-title">{app.role}</div>
                        <div className="job-card-company">
                          {app.company}
                          {app.company_batch && (
                            <span className="batch">({app.company_batch})</span>
                          )}
                        </div>
                        <div className="job-card-meta">
                          <span className={`badge ${getBadgeClass(app.status)}`}>
                            {app.status}
                          </span>
                          <span className="job-card-tag">
                            📅 {new Date(app.applied_at).toLocaleDateString()}
                          </span>
                        </div>
                        {app.message_sent && (
                          <div className="job-card-pitch mt-2">
                            <strong style={{ color: "var(--accent-violet)", fontSize: 11 }}>
                              MESSAGE SENT:
                            </strong>
                            <br />
                            {app.message_sent}
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Sidebar */}
        <div className="sidebar">
          {/* Agent Status Feed */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">🤖 Agent Activity</span>
              {isRunning && <span className="spinner" />}
            </div>
            {statusEvents.length === 0 ? (
              <div className="text-xs text-muted" style={{ textAlign: "center", padding: 20 }}>
                {isRunning ? "Waiting for agent updates..." : "Click Run Discovery to start"}
              </div>
            ) : (
              <div className="status-feed" ref={statusRef}>
                {statusEvents.map((evt, i) => (
                  <div key={i} className="status-line slide-in">
                    <span className="agent-tag">{evt.agent}</span>
                    <span className="msg">{evt.message}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Grill Progress */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">👤 Profile Progress</span>
            </div>
            <div className="progress-bar">
              <div
                className="progress-fill"
                style={{ width: grillData?.is_complete ? "100%" : "0%" }}
              />
            </div>
            <div className="text-xs text-secondary mt-2">
              {grillData?.is_complete
                ? "Profile complete ✓"
                : `Next: ${grillData?.label || "Loading..."}`}
            </div>
            {!grillData?.is_complete && (
              <button
                className="btn btn-ghost btn-sm mt-2"
                onClick={() => { setActiveTab("grill"); fetchGrill(); }}
                style={{ width: "100%" }}
              >
                Continue Grill Me →
              </button>
            )}
          </div>

          {/* Quick Actions */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">⚡ Quick Actions</span>
            </div>
            <div className="flex-col gap-2">
              <button
                className="btn btn-ghost btn-sm"
                onClick={runDiscovery}
                disabled={isRunning}
                style={{ width: "100%" }}
              >
                🔍 Scout New Jobs
              </button>
              <button
                className="btn btn-ghost btn-sm"
                onClick={() => { setFilterStatus("matched"); setActiveTab("jobs"); }}
                style={{ width: "100%" }}
              >
                🎯 View Matched Jobs
              </button>
              <button
                className="btn btn-ghost btn-sm"
                onClick={() => { setActiveTab("tracker"); fetchApplications(); }}
                style={{ width: "100%" }}
              >
                📊 View Applications
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
