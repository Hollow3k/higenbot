import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { useStudioStore } from "../store/useStudioStore";
import { useStudioWebSocket } from "../hooks/useStudioWebSocket";
import { apiFetch } from "../lib/api";
import { getLocalProject } from "../lib/projectStorage";
import { AgentStatusBar } from "../components/AgentStatusBar";
import { ActivityLog } from "../components/ActivityLog";
import { FileExplorer } from "../components/FileExplorer";
import { CodeViewer } from "../components/CodeViewer";
import { PreviewPane } from "../components/PreviewPane";
import { PromptInput } from "../components/PromptInput";
import { ChatPane } from "../components/ChatPane";

export default function StudioPage() {
  const { runId } = useParams();
  const location = useLocation();
  const isExistingProjectRoute = Boolean(runId && !location.state);
  const [projectLoading, setProjectLoading] = useState(isExistingProjectRoute);
  const { connect } = useStudioWebSocket();
  const runStatus = useStudioStore((s) => s.runStatus);
  const prompt = useStudioStore((s) => s.prompt);
  const setPrompt = useStudioStore((s) => s.setPrompt);
  const loadProject = useStudioStore((s) => s.loadProject);
  const reset = useStudioStore((s) => s.reset);
  const hasFiles = useStudioStore(
    (s) => Object.keys(s.files).length > 0
  );

  // Reset store when navigating to /studio without a runId (new game)
  useEffect(() => {
    if (!runId) {
      reset();
    }
  }, [runId, reset]);

  // Load an existing project when opened from the projects list.
  useEffect(() => {
    if (!runId || location.state) return;

    const projectId = runId;
    let cancelled = false;
    setProjectLoading(true);
    async function loadExistingProject() {
      try {
        try {
          const response = await apiFetch(`/api/projects/${projectId}`);
          if (response.ok) {
            const project = await response.json();
            if (!cancelled) loadProject(project);
            return;
          }
        } catch {
          // Fall back to the browser copy when the API is unavailable.
        }

        const localProject = getLocalProject(projectId);
        if (!cancelled && localProject) loadProject(localProject);
      } finally {
        if (!cancelled) setProjectLoading(false);
      }
    }

    loadExistingProject();
    return () => {
      cancelled = true;
    };
  }, [runId, location.state, loadProject]);

  // Auto-start if navigated from projects page with a prompt in state
  useEffect(() => {
    const state = location.state as { prompt?: string } | null;
    if (state?.prompt && runId && runStatus === "idle") {
      setPrompt(state.prompt);
      connect(runId, state.prompt);
    }
  }, [runId, location.state, runStatus, setPrompt, connect]);

  return (
    <div className="flex flex-col h-screen bg-zinc-950 text-zinc-100 font-inter">
      {/* Top bar */}
      <header className="flex items-center justify-between border-b border-zinc-800 px-4 py-2">
        <Link to="/projects" className="font-bm-hanna text-xl text-zinc-100 hover:text-zinc-300 transition-colors">
          Higenbot
        </Link>
        <div className="flex items-center gap-3">
          {runStatus !== "idle" && (
            <span className="text-[10px] uppercase tracking-wider text-zinc-500">
              studio
            </span>
          )}
          <Link
            to="/projects"
            className="text-xs text-zinc-500 hover:text-zinc-200 transition-colors"
          >
            Projects
          </Link>
        </div>
      </header>

      {/* Agent progress */}
      <AgentStatusBar />

      {/* Main content area */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {projectLoading ? (
          <div className="flex-1 flex flex-col items-center justify-center gap-4 text-zinc-500">
            <div className="w-8 h-8 border-2 border-zinc-700 border-t-zinc-400 rounded-full animate-spin" />
            <p className="text-sm text-zinc-400">Loading project...</p>
          </div>
        ) : runStatus === "connecting" ? (
          /* Connecting state: full-area spinner */
          <div className="flex-1 flex flex-col items-center justify-center gap-4 text-zinc-500">
            <div className="w-8 h-8 border-2 border-zinc-700 border-t-zinc-400 rounded-full animate-spin" />
            <div className="text-center space-y-1">
              <p className="text-sm text-zinc-400">Waking up the game studio…</p>
              <p className="text-xs text-zinc-600">
                Cold starts can take up to a minute — hang tight
              </p>
            </div>
          </div>
        ) : runStatus === "idle" ? (
          /* Idle state: centered prompt */
          <div className="flex-1 flex flex-col items-center justify-center px-4">
            <div className="w-full max-w-xl space-y-4">
              <div className="text-center space-y-2 mb-8">
                <h2 className="text-2xl font-semibold text-zinc-100">
                  What game should we build?
                </h2>
                <p className="text-sm text-zinc-500">
                  Describe a game and our AI agents will design and code it for you.
                </p>
              </div>
              <PromptInput />
            </div>
          </div>
        ) : (
          /* Active state: split layout */
          <>
            {runStatus === "running" ? (
              <PromptInput />
            ) : (
              <div className="border-b border-zinc-800 px-4 py-3">
                <p className="text-[10px] uppercase tracking-wider text-zinc-600">
                  Original prompt
                </p>
                <p className="mt-1 truncate text-sm text-zinc-300" title={prompt}>
                  {prompt}
                </p>
              </div>
            )}

            {/* Activity log */}
            <div className="border-t border-zinc-800">
              <ActivityLog />
            </div>

            {/* Code + Preview split */}
            {hasFiles && (
              <div className="flex-1 flex border-t border-zinc-800 overflow-hidden">
                {/* Left: files + code */}
                <div className="flex flex-1 overflow-hidden">
                  <FileExplorer />
                  <CodeViewer />
                </div>

                {/* Right: preview + chat. The chat stays collapsed until it is
                    asked for, so the game keeps the whole pane instead of
                    giving up half of it to the edit box. */}
                <div className="flex flex-col w-1/2 min-h-0 border-l border-zinc-800">
                  <PreviewPane />
                  {runStatus === "done" && <ChatPane />}
                </div>
              </div>
            )}

            {/* Preview when no files yet */}
            {!hasFiles && (
              <div className="flex-1 border-t border-zinc-800">
                <PreviewPane />
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
