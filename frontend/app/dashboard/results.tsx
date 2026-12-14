"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiRequest, apiResponse, modes, runPath, type RadarEvent, type RunSnapshot, type Verification } from "@/lib/radar-api";

const dateFormat = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium", timeZone: "Asia/Kolkata",
});
const timeFormat = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata",
});
const statusNames: Record<RadarEvent["status"], string> = {
  open: "Registration open", closed: "Closed", opens_later: "Opens later",
  cancelled: "Cancelled", unverified: "Unverified",
};

function formatDate(value: string | null, withTime = false) {
  if (!value) return "Not stated";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "Not stated" : (withTime ? timeFormat : dateFormat).format(date);
}

function safeLink(value: string | null) {
  if (!value) return undefined;
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : undefined;
  } catch {
    return undefined;
  }
}

function EventCard({ event }: { event: RadarEvent }) {
  const registration = safeLink(event.registration_url);
  const listing = safeLink(event.event_url);
  const location = [event.venue, event.region].filter(Boolean).join(", ");
  const dates = formatDate(event.start_date) + (event.end_date && event.end_date !== event.start_date ? ` – ${formatDate(event.end_date)}` : "");
  return (
    <article className="space-y-3 rounded-md border p-4 text-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold">{event.event_name}</h3>
          <p className="text-muted-foreground">{event.organiser || "Organiser not stated"} · {modes[event.mode]}</p>
        </div>
        <span className={event.status === "open" ? "rounded-md bg-emerald-50 px-2 py-1 text-xs text-emerald-800" :
          "rounded-md bg-muted px-2 py-1 text-xs"}>{statusNames[event.status]}</span>
      </div>
      <dl className="grid gap-2 sm:grid-cols-2">
        {[
          ["Event dates", dates],
          ["Registration deadline (IST)", formatDate(event.registration_deadline, true)],
          ["Location", location || "Not stated"],
          ["Team size", event.team_size || "Not stated"],
          ["Fee", event.fee || "Not stated"],
          ["Prize", event.prize_pool || "Not stated"],
          ...(event.registration_opens ? [["Registration opens (IST)", formatDate(event.registration_opens, true)]] : []),
        ].map(([label, value]) => <div key={label}>
          <dt className="text-xs text-muted-foreground">{label}</dt><dd>{value}</dd>
        </div>)}
      </dl>
      {event.themes.length > 0 && <p className="text-muted-foreground">{event.themes.join(" · ")}</p>}
      {event.status_reason && <p className="text-muted-foreground">{event.status_reason}</p>}
      <div className="border-t pt-3">
        <p><strong className="capitalize">{event.eligibility_label}</strong> · {event.eligibility_reason}</p>
        {event.eligibility_quote && event.quote_verified && <blockquote className="mt-2 border-l-2 pl-3 text-muted-foreground">
          <span className="block text-xs font-medium">Verified source quote</span>{event.eligibility_quote}
        </blockquote>}
      </div>
      {event.score !== null && <p><strong>Match score: {event.score.toFixed(1)}/100</strong>{event.rank_explanation ? ` · ${event.rank_explanation}` : ""}</p>}
      {event.score_breakdown && <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {([["interest", 40], ["urgency", 25], ["fit", 20], ["prize", 15]] as const).map(([key, max]) => {
          const points = event.score_breakdown?.[key];
          return typeof points === "number" && <li key={key}>
            <label className="flex flex-col gap-1 text-xs capitalize">{key} {Number(points.toFixed(1))}/{max}
              <progress className="h-1.5 w-full accent-zinc-700" value={points} max={max} />
            </label>
          </li>;
        })}
      </ul>}
      <div className="flex flex-wrap items-center gap-3">
        {event.status === "open" && registration && <Button asChild size="sm"><a href={registration} target="_blank" rel="noreferrer">Open registration</a></Button>}
        {listing && <a className="underline underline-offset-2" href={listing} target="_blank" rel="noreferrer">Event page</a>}
      </div>
      <details className="text-xs text-muted-foreground">
        <summary className="cursor-pointer">{event.sources.length} source{event.sources.length === 1 ? "" : "s"} · Retrieved {formatDate(event.retrieved_at, true)} IST</summary>
        <ul className="space-y-1 pt-2">
          {event.sources.map((source) => <li key={source.url}>
            <a className="underline" href={safeLink(source.url)} target="_blank" rel="noreferrer">{source.source}</a>
            {" · "}{formatDate(source.retrieved_at, true)} IST
          </li>)}
        </ul>
      </details>
    </article>
  );
}

function Calendar({ events }: { events: RadarEvent[] }) {
  const dated = events.filter((event) => event.start_date).sort((a, b) => a.start_date!.localeCompare(b.start_date!));
  const firstMonth = dated[0]?.start_date?.slice(0, 7) ?? new Date().toISOString().slice(0, 7);
  const [monthOffset, setMonthOffset] = useState(0);
  const [year, month] = firstMonth.split("-").map(Number);
  const start = new Date(Date.UTC(year, month - 1 + monthOffset, 1));
  const monthKey = start.toISOString().slice(0, 7);
  const days = new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + 1, 0)).getUTCDate();
  const mondayOffset = (start.getUTCDay() + 6) % 7;

  return <div className="space-y-3">
    <div className="flex items-center justify-between gap-3">
      <Button variant="outline" size="sm" onClick={() => setMonthOffset((offset) => offset - 1)}>Previous</Button>
      <h3 className="text-sm font-medium">{start.toLocaleDateString("en-IN", { month: "long", year: "numeric", timeZone: "UTC" })}</h3>
      <Button variant="outline" size="sm" onClick={() => setMonthOffset((offset) => offset + 1)}>Next</Button>
    </div>
    <div className="overflow-x-auto">
      <div className="grid min-w-[36rem] grid-cols-7 gap-px overflow-hidden rounded-md border bg-border">
        {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((day) => <div key={day} className="bg-muted p-2 text-xs">{day}</div>)}
        {Array.from({ length: mondayOffset + days }, (_, index) => {
          const day = index - mondayOffset + 1;
          const key = monthKey + "-" + String(day).padStart(2, "0");
          return <div key={index} className="min-h-16 min-w-0 bg-card p-1.5 text-xs">
            {day > 0 && <><span>{day}</span>
              {dated.filter((event) => event.start_date === key).map((event) => (
                <a key={event.id} href={safeLink(event.event_url)} target="_blank" rel="noreferrer"
                  className="mt-1 block rounded bg-muted px-1 py-0.5 break-words underline">{event.event_name}</a>
              ))}
            </>}
          </div>;
        })}
      </div>
    </div>
    {dated.length < events.length && <p className="text-xs text-muted-foreground">Events without start dates are available in the list view.</p>}
  </div>;
}

export function Results({ runId, result, running }: { runId?: string; result?: RunSnapshot; running: boolean }) {
  return <Card id="results" className="scroll-mt-4 shadow-sm">
    <CardHeader><CardTitle className="text-base">Results</CardTitle></CardHeader>
    <CardContent>
      {result && runId ? <RunResults key={runId} runId={runId} result={result} busy={running} /> :
        <p className="rounded-md border border-dashed p-6 text-center text-sm text-muted-foreground">
          {running ? "Waiting for ranked events. Follow the progress in Source activity." : "Run a search to see events."}
        </p>}
    </CardContent>
  </Card>;
}

function RunResults({ runId, result, busy }: { runId: string; result: RunSnapshot; busy: boolean }) {
  const [status, setStatus] = useState("");
  const [mode, setMode] = useState("");
  const [calendar, setCalendar] = useState(false);
  const [action, setAction] = useState("");
  const [error, setError] = useState("");
  const [verification, setVerification] = useState<Verification[]>();
  const [digest, setDigest] = useState("");
  const [copied, setCopied] = useState(false);
  const matches = (event: RadarEvent) => (!status || event.status === status) && (!mode || event.mode === mode);
  const filtered = result.events.filter(matches);
  const excluded = result.excluded.filter(matches);
  const canAct = !action && !busy && result.events.length > 0;

  async function handleAction(kind: string) {
    const path = runPath(runId);
    setError("");
    setAction(kind);
    try {
      if (kind === "verify") {
        setVerification(undefined);
        setVerification(await apiRequest<Verification[]>(path + "/verify-sample?n=10", { method: "POST" }));
      } else if (kind === "digest") {
        setCopied(false);
        setDigest(await (await apiResponse(path + "/digest")).text());
      } else {
        const response = await apiResponse(path + "/export." + kind);
        const blobUrl = URL.createObjectURL(await response.blob());
        const link = document.createElement("a");
        link.href = blobUrl;
        link.download = "hackathon-radar." + kind;
        link.click();
        setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The request failed.");
    } finally {
      setAction("");
    }
  }

  return <div className="space-y-4">
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <label className="flex items-center gap-2">Status
        <select className="rounded border bg-background p-1.5" value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">All</option>
          {Object.entries(statusNames).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <label className="flex items-center gap-2">Mode
        <select className="rounded border bg-background p-1.5" value={mode} onChange={(event) => setMode(event.target.value)}>
          <option value="">All</option>
          {Object.entries(modes).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <Button variant="ghost" size="sm" onClick={() => setCalendar(!calendar)}>{calendar ? "List view" : "Calendar view"}</Button>
    </div>
    <div className="flex flex-wrap gap-2">
      {([["verify", "Verify 10 random links"], ["csv", "CSV"], ["json", "JSON"], ["ics", "Calendar file"], ["digest", "WhatsApp digest"]]).map(([kind, label]) =>
        <Button key={kind} disabled={!canAct} variant="outline" size="sm" onClick={() => void handleAction(kind)}>
          {action === kind ? "Working…" : label}
        </Button>
      )}
    </div>
    {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    {verification && <div className="overflow-x-auto rounded border">
      <table className="w-full text-left text-xs">
        <caption className="p-2 text-left font-medium">Registration link checks</caption>
        <thead className="bg-muted"><tr>{["Event", "Link reachable", "Closed marker", "Consistent", "Checked (IST)"].map((heading) => <th key={heading} scope="col" className="p-2">{heading}</th>)}</tr></thead>
        <tbody>{verification.map((item, index) => <tr key={index} className="border-t">
          <td className="p-2"><a className="underline" href={safeLink(item.url)} target="_blank" rel="noreferrer">{item.event_name}</a></td>
          <td className="p-2">{item.http_ok ? "Yes" : "No"}</td>
          <td className="p-2">{item.closed_marker_found ? "Found" : "None found"}</td>
          <td className="p-2">{item.consistent ? "Yes" : "No"}</td>
          <td className="p-2">{formatDate(item.checked_at, true)}</td>
        </tr>)}</tbody>
      </table>
      {!verification.length && <p className="p-2 text-xs text-muted-foreground">No links available to check.</p>}
    </div>}
    {digest && <div className="space-y-2">
      <label className="text-sm font-medium" htmlFor="digest">WhatsApp digest</label>
      <textarea id="digest" className="block w-full rounded border bg-background p-2 text-sm" rows={7} readOnly value={digest} />
      <Button variant="outline" size="sm" onClick={async () => {
        try {
          await navigator.clipboard.writeText(digest);
          setCopied(true);
        } catch {
          setError("Select the digest text to copy it.");
        }
      }}>{copied ? "Copied" : "Copy digest"}</Button>
    </div>}
    <p className="text-sm text-muted-foreground" role="status">
      {filtered.length ? `${filtered.length} matching event${filtered.length === 1 ? "" : "s"}` :
        result.events.length ? "No events match these filters." : "The pipeline returned no matching events."}
    </p>
    {calendar ? <Calendar events={filtered} /> : filtered.map((event) => <EventCard key={event.id} event={event} />)}
    {excluded.length > 0 && <details>
      <summary className="cursor-pointer text-sm font-medium">Not eligible ({excluded.length})</summary>
      <div className="mt-3 space-y-3">{excluded.map((event) => <EventCard key={event.id} event={event} />)}</div>
    </details>}
  </div>;
}
