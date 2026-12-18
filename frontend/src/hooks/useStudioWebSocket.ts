import { useCallback, useRef } from "react";
import { useStudioStore } from "../store/useStudioStore";
import type { WsEvent } from "../types/ws";

const WS_BASE = import.meta.env.VITE_WS_URL ?? "ws://127.0.0.1:8000";

export function useStudioWebSocket() {
  const wsRef = useRef<WebSocket | null>(null);
  // Once the run has reported its outcome, the socket closing is expected and
  // must never be turned into a failed run.
  const finishedRef = useRef(false);
  const { handleEvent, startConnecting, startRun } = useStudioStore();

  const connect = useCallback(
    (runId: string, prompt: string) => {
      if (wsRef.current) {
        wsRef.current.close();
      }

      finishedRef.current = false;
      startConnecting();

      const ws = new WebSocket(`${WS_BASE}/ws/run/${runId}`);
      wsRef.current = ws;

      ws.onopen = () => {
        startRun();
        ws.send(JSON.stringify({ prompt }));
      };

      ws.onmessage = (e) => {
        try {
          const event: WsEvent = JSON.parse(e.data);
          if (event.type === "run_complete" || event.type === "run_error") {
            finishedRef.current = true;
            // The server has said its last word; close our end instead of
            // leaving a socket the proxy will kill later as an error.
            ws.close();
          }
          handleEvent(event);
        } catch {
          // ignore malformed messages
        }
      };

      ws.onerror = () => {
        if (finishedRef.current) return;
        finishedRef.current = true;
        useStudioStore.getState().handleEvent({
          type: "run_error" as const,
          message: "WebSocket connection error",
          timestamp: new Date().toISOString(),
        });
      };

      ws.onclose = () => {
        wsRef.current = null;
        if (finishedRef.current) return;
        finishedRef.current = true;
        // Closed without an outcome: say so instead of leaving the studio
        // spinning forever.
        useStudioStore.getState().handleEvent({
          type: "run_error" as const,
          message: "The connection closed before the run finished. Try again.",
          timestamp: new Date().toISOString(),
        });
      };
    },
    [handleEvent, startConnecting, startRun]
  );

  const disconnect = useCallback(() => {
    finishedRef.current = true;
    wsRef.current?.close();
    wsRef.current = null;
  }, []);

  return { connect, disconnect };
}
