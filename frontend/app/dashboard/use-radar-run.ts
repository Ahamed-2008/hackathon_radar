"use client";

import { useEffect, useRef, useState } from "react";
import { apiResponse, retrieveRun, runPath, startRun, streamRun, type Profile, type RunSnapshot, type SourceReport, type ToolCall } from "@/lib/radar-api";

type SourceProgress = {
  started?: boolean;
  discovered?: number;
  report?: SourceReport;
};

type RunState = {
  running: boolean;
  runId?: string;
  stage?: string;
  result?: RunSnapshot;
  error?: string;
  tools: ToolCall[];
  sourceProgress: Record<string, SourceProgress>;
};

const initialState: RunState = { running: false, tools: [], sourceProgress: {} };

export function useRadarRun() {
  const [state, setState] = useState<RunState>(initialState);
  const active = useRef<{ controller: AbortController; close?: () => void }>();

  useEffect(() => () => {
    active.current?.controller.abort();
    active.current?.close?.();
  }, []);

  async function search(profile: Profile) {
    active.current?.controller.abort();
    active.current?.close?.();

    const controller = new AbortController();
    const request: NonNullable<typeof active.current> = { controller };
    active.current = request;
    setState({ ...initialState, running: true });

    function fail(error: unknown) {
      if (controller.signal.aborted) return;
      setState((previous) => ({
        ...previous,
        running: false,
        error: error instanceof Error ? error.message : String(error),
      }));
    }

    try {
      const { run_id: runId } = await startRun(profile, controller.signal);
      if (controller.signal.aborted) return;

      const finish = async () => {
        try {
          const result = await retrieveRun(runId, controller.signal);
          if (!controller.signal.aborted) {
            setState((previous) => ({ ...previous, running: false, runId, result }));
          }
        } catch (error) {
          fail(error);
        }
      };

      request.close = streamRun(runId, (message) => {
        if (controller.signal.aborted) return;
        switch (message.type) {
          case "done":
            void finish();
            break;
          case "error":
            fail(message.message);
            break;
          case "stage":
            setState((previous) => ({ ...previous, stage: message.stage }));
            break;
          case "tool_call":
            setState((previous) => ({ ...previous, tools: [...previous.tools, message] }));
            break;
          case "source_done":
          case "source_started":
          case "partial_events":
            setState((previous) => ({
              ...previous,
              sourceProgress: {
                ...previous.sourceProgress,
                [message.source]: {
                  ...previous.sourceProgress[message.source],
                  ...(message.type === "source_done" ? { report: message } :
                    message.type === "source_started" ? { started: true } : { discovered: message.count }),
                },
              },
            }));
            break;
        }
      }, fail);
    } catch (error) {
      fail(error);
    }
  }

  async function rerank(profile: Profile) {
    if (!state.runId || state.running) return;
    const runId = state.runId;
    const controller = new AbortController();
    active.current = { controller };
    setState((previous) => ({ ...previous, running: true, error: undefined, stage: "rank" }));

    try {
      await apiResponse(runPath(runId) + "/rerank", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(profile),
        signal: controller.signal,
      });
      const result = await retrieveRun(runId, controller.signal);
      if (!controller.signal.aborted) {
        setState((previous) => ({ ...previous, result, stage: "done", running: false }));
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setState((previous) => ({
          ...previous, running: false, stage: undefined,
          error: error instanceof Error ? error.message : "Could not re-rank this run.",
        }));
      }
    }
  }

  return { state, search, rerank };
}
