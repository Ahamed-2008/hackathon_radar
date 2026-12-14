const base = (process.env.NEXT_PUBLIC_RADAR_API_URL || "http://localhost:8000").replace(/\/$/, "");

export function apiUrl(path: string) {
  return base + path;
}

export function runPath(runId: string) {
  return "/api/runs/" + encodeURIComponent(runId);
}

export async function apiRequest<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await apiResponse(path, options);
  return response.json();
}

export async function apiResponse(path: string, options?: RequestInit) {
  const response = await fetch(apiUrl(path), options);
  if (!response.ok) {
    if (response.status === 501) {
      throw new Error("This feature is not available in the pipeline yet.");
    }
    const body: { detail?: unknown } = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${response.status}).`);
  }
  return response;
}

export const interests = {
  ai_ml: "AI / ML", web: "Web", web3: "Web3", security: "Security",
  design: "Design", mobile: "Mobile", data: "Data", iot_hardware: "IoT / hardware", open: "Open theme",
};

export const modes = { online: "Online", hybrid: "Hybrid", onsite: "On-site", "not stated": "Not stated" };

export type Profile = {
  institution: string;
  year_of_study: number;
  team_size: number;
  interests: (keyof typeof interests)[];
  mode_pref: (keyof typeof modes)[];
  region: string | null;
  window_days: number;
  women_only_ok: boolean | null;
};

export type RadarEvent = {
  id: string;
  event_name: string;
  organiser: string | null;
  type: string;
  start_date: string | null;
  end_date: string | null;
  registration_deadline: string | null;
  registration_opens: string | null;
  mode: keyof typeof modes;
  venue: string | null;
  region: string | null;
  eligibility_label: "eligible" | "likely eligible" | "not eligible" | "unclear";
  eligibility_reason: string;
  eligibility_quote: string | null;
  quote_verified: boolean;
  team_size: string | null;
  fee: string | null;
  prize_pool: string | null;
  themes: string[];
  event_url: string;
  registration_url: string | null;
  sources: { source: string; url: string; retrieved_at: string }[];
  retrieved_at: string;
  status: "open" | "opens_later" | "closed" | "cancelled" | "unverified";
  status_reason: string;
  days_remaining: number | null;
  score: number | null;
  score_breakdown: Record<string, number> | null;
  rank_explanation: string | null;
};

export type SourceReport = {
  source: string;
  ok: boolean;
  events_found: number;
  ms: number;
  tool_used: string;
  error: string | null;
  fallback_used: boolean;
};

export type Calls = { search: number; fetch_urls: number; agent: number; paid_calls?: number };

export type RunSnapshot = {
  status: string;
  events: RadarEvent[];
  excluded: RadarEvent[];
  sources: SourceReport[];
  calls: Calls;
};

export type Verification = {
  event_name: string;
  url: string;
  http_ok: boolean;
  closed_marker_found: boolean;
  consistent: boolean;
  checked_at: string;
};

export type Meta = {
  interests: (keyof typeof interests)[];
  modes: (keyof typeof modes)[];
  sources: string[];
  default_window_days: number;
};

export type ToolCall = {
  tool: string;
  target: string;
  ms: number;
  ok: boolean;
  error?: string | null;
  calls_so_far: Calls | number;
};

export type RunMessage =
  | { type: "stage"; stage: string }
  | { type: "source_started"; source: string }
  | ({ type: "source_done" } & SourceReport)
  | ({ type: "tool_call" } & ToolCall)
  | { type: "partial_events"; source: string; count: number }
  | { type: "done"; run_id: string; total_events: number; excluded: number; calls: Calls }
  | { type: "error"; message: string };

export async function startRun(profile: Profile, signal?: AbortSignal) {
  return apiRequest<{ run_id: string }>("/api/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(profile),
    signal,
  });
}

export function retrieveRun(runId: string, signal?: AbortSignal) {
  return apiRequest<RunSnapshot>(runPath(runId), { signal });
}

export function streamRun(
  runId: string,
  onMessage: (message: RunMessage) => void,
  onDisconnect: (message: string) => void,
) {
  const stream = new EventSource(apiUrl(runPath(runId) + "/stream"));
  function receive(event: MessageEvent<string>) {
    let message: RunMessage;
    try {
      message = JSON.parse(event.data);
    } catch {
      stream.close();
      onDisconnect("The pipeline sent an unreadable progress update.");
      return;
    }

    if (message.type === "done" || message.type === "error") stream.close();
    onMessage(message);
  }

  // Support JSON delivered as a default SSE message or with a named event.
  for (const type of ["message", "stage", "source_started", "source_done", "tool_call", "partial_events", "done"]) {
    stream.addEventListener(type, receive as EventListener);
  }
  stream.addEventListener("error", (event) => {
    if (event instanceof MessageEvent) {
      receive(event);
    } else if (stream.readyState === EventSource.CLOSED) {
      onDisconnect("The pipeline closed the progress stream.");
    } else {
      onDisconnect("The connection to the pipeline was interrupted.");
      stream.close();
    }
  });
  return () => stream.close();
}
