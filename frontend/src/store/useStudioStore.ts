import { create } from "zustand";
import type { AgentName, WsEvent } from "../types/ws";
import { getLocalProject, saveLocalProject } from "../lib/projectStorage";

export type RunStatus = "idle" | "connecting" | "running" | "done" | "error";

export interface LogEntry {
  id: string;
  type: "agent_start" | "agent_done" | "file_written" | "info" | "error";
  message: string;
  timestamp: string;
}

interface StudioState {
  // Run state
  runStatus: RunStatus;
  currentAgent: AgentName | null;
  prompt: string;
  runId: string | null;
  /** Server-side project id; the run id is what the socket needs, this is what the list uses. */
  projectId: string | null;

  // Generated output
  files: Record<string, string>;
  selectedFile: string | null;

  // Activity log
  log: LogEntry[];

  // QA
  qaPassed: boolean | null;
  errorMessage: string | null;

  // Actions
  setPrompt: (prompt: string) => void;
  setRunId: (runId: string) => void;
  setProjectId: (projectId: string | null) => void;
  loadProject: (project: {
    id: string;
    prompt: string;
    status: string;
    files: Record<string, string>;
  }) => void;
  startConnecting: () => void;
  startRun: () => void;
  handleEvent: (event: WsEvent) => void;
  selectFile: (path: string | null) => void;
  reset: () => void;
}

let logId = 0;
const nextId = () => String(++logId);

export const useStudioStore = create<StudioState>((set, get) => ({
  runStatus: "idle",
  currentAgent: null,
  prompt: "",
  runId: null,
  projectId: null,
  files: {},
  selectedFile: null,
  log: [],
  qaPassed: null,
  errorMessage: null,

  setPrompt: (prompt) => set({ prompt }),

  setRunId: (runId) => set({ runId }),

  setProjectId: (projectId) => set({ projectId }),

  loadProject: (project) => {
    const filePaths = Object.keys(project.files);
    set({
      runId: project.id,
      projectId: project.id,
      prompt: project.prompt,
      runStatus: project.status === "error" ? "error" : "done",
      files: project.files,
      selectedFile: filePaths[0] ?? null,
      currentAgent: null,
      log: [],
      qaPassed: project.status !== "error",
      errorMessage: project.status === "error" ? "This project ended with an error." : null,
    });
  },

  startConnecting: () =>
    set({
      runStatus: "connecting",
      currentAgent: null,
      files: {},
      selectedFile: null,
      log: [],
      qaPassed: null,
      errorMessage: null,
    }),

  startRun: () =>
    set({
      runStatus: "running",
      currentAgent: null,
      files: {},
      selectedFile: null,
      log: [],
      qaPassed: null,
      errorMessage: null,
    }),

  handleEvent: (event) =>
    set((state) => {
      switch (event.type) {
        case "agent_start":
          return {
            currentAgent: event.agent,
            runStatus: "running",
            log: [
              ...state.log,
              {
                id: nextId(),
                type: "agent_start",
                message: `${formatAgent(event.agent)} started`,
                timestamp: event.timestamp,
              },
            ],
          };

        case "agent_done":
          return {
            currentAgent: null,
            log: [
              ...state.log,
              {
                id: nextId(),
                type: "agent_done",
                message: `${formatAgent(event.agent)} finished`,
                timestamp: event.timestamp,
              },
            ],
          };

        case "file_written":
          return {
            files: { ...state.files, [event.path]: event.content },
            selectedFile: state.selectedFile ?? event.path,
            log: [
              ...state.log,
              {
                id: nextId(),
                type: "file_written",
                message: event.path,
                timestamp: event.timestamp,
              },
            ],
          };

        case "run_complete": {
          // Save to localStorage, under the project id the list links to.
          const { runId, projectId, prompt, files } = get();
          const localId = projectId ?? runId;
          if (localId && prompt) {
            saveLocalProject({
              id: localId,
              prompt,
              status: event.qa_passed ? "done" : "error",
              created_at: new Date().toISOString(),
              files: { ...files, ...state.files },
            });
          }

          return {
            runStatus: "done",
            currentAgent: null,
            qaPassed: event.qa_passed,
            log: [
              ...state.log,
              {
                id: nextId(),
                type: "info",
                message:
                  event.qa_available === false
                    ? "Build complete — type check unavailable"
                    : event.qa_passed
                      ? "Build complete — QA passed"
                      : "Build complete — QA failed",
                timestamp: event.timestamp,
              },
              ...(event.persisted === false
                ? [
                    {
                      id: nextId(),
                      type: "info" as const,
                      message:
                        "Kept in this browser only — the server could not store this project",
                      timestamp: event.timestamp,
                    },
                  ]
                : []),
            ],
          };
        }

        case "run_error": {
          // A socket error that lands after the run finished is noise: the
          // outcome is already final, and treating it as a failure is what
          // blanked a finished game's preview and its entry in the list.
          if (state.runStatus === "done") return {};

          // Record the failure, but never overwrite a project that already
          // saved its files.
          const { runId: rId, projectId: pId, prompt: p } = get();
          const localId = pId ?? rId;
          if (localId && p && !getLocalProject(localId)) {
            saveLocalProject({
              id: localId,
              prompt: p,
              status: "error",
              created_at: new Date().toISOString(),
              files: {},
            });
          }

          return {
            runStatus: "error",
            currentAgent: null,
            errorMessage: event.message,
            log: [
              ...state.log,
              {
                id: nextId(),
                type: "error",
                message: event.message,
                timestamp: event.timestamp,
              },
            ],
          };
        }

        default:
          return {};
      }
    }),

  selectFile: (path) => set({ selectedFile: path }),

  reset: () =>
    set({
      runStatus: "idle",
      currentAgent: null,
      prompt: "",
      runId: null,
      projectId: null,
      files: {},
      selectedFile: null,
      log: [],
      qaPassed: null,
      errorMessage: null,
    }),
}));

function formatAgent(name: AgentName): string {
  const map: Record<AgentName, string> = {
    creative_director: "Creative Director",
    game_designer: "Game Designer",
    gameplay_programmer: "Programmer",
    qa_tester: "QA Tester",
  };
  return map[name] ?? name;
}
