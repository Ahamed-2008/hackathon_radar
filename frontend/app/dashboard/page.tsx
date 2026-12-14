"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Activity, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest, interests, modes, type Meta, type Profile } from "@/lib/radar-api";
import DashboardLayout from "./DashboadLayout";
import { Results } from "./results";
import { useRadarRun } from "./use-radar-run";

const sourceNames: Record<string, string> = {
  devfolio: "Devfolio", unstop: "Unstop", luma: "Luma", devpost: "Devpost", mlh: "MLH", ctftime: "CTFtime",
};
const stages: Record<string, string> = {
  discovery: "Finding events", extraction: "Reading listings", normalise: "Standardising details",
  dedup: "Merging duplicates", eligibility: "Checking eligibility", verify: "Checking registration",
  rank: "Ranking events", done: "Search complete",
};
const initialModes: Profile["mode_pref"] = ["online", "hybrid", "onsite"];

function readProfile(form: HTMLFormElement): Profile {
  const fields = new FormData(form);
  const modePreferences = fields.getAll("mode_pref") as Profile["mode_pref"];
  const eligibility = fields.get("women_only_ok");
  return {
    institution: String(fields.get("institution")).trim(),
    year_of_study: Number(fields.get("year_of_study")),
    team_size: Number(fields.get("team_size")),
    interests: fields.getAll("interests") as Profile["interests"],
    mode_pref: modePreferences.length ? modePreferences : initialModes,
    region: String(fields.get("region")).trim() || null,
    window_days: Number(fields.get("window_days")),
    women_only_ok: eligibility === "unknown" ? null : eligibility === "yes",
  };
}

export default function DashboardPage() {
  const { state, search, rerank } = useRadarRun();
  const [meta, setMeta] = useState<Meta>();
  const [formError, setFormError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    apiRequest<Meta>("/api/meta", { signal: controller.signal }).then(setMeta).catch(() => {});
    return () => controller.abort();
  }, []);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const profile = readProfile(event.currentTarget);
    if (!profile.institution || !profile.interests.length) {
      setFormError("Enter your institution and select at least one interest.");
      return;
    }
    setFormError("");
    const button = (event.nativeEvent as SubmitEvent).submitter;
    if (button?.getAttribute("value") === "rerank") void rerank(profile);
    else void search(profile);
  }

  const lastCall = state.tools[state.tools.length - 1]?.calls_so_far;
  const calls = state.result?.calls ?? lastCall;
  const sourceList = meta?.sources ?? Object.keys(sourceNames);

  return (
    <DashboardLayout>
      <header className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">Find hackathons</h1>
        <p className="mt-1 text-sm text-muted-foreground">Find upcoming events that fit your interests and student profile.</p>
      </header>
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_17rem]">
        <div className="min-w-0 space-y-5">
          <Card id="search" className="scroll-mt-4 shadow-sm">
            <CardHeader><CardTitle className="text-base">Search profile</CardTitle></CardHeader>
            <CardContent>
              <form className="grid gap-4 sm:grid-cols-2" onSubmit={submit}>
                <fieldset className="space-y-2 sm:col-span-2">
                  <legend className="text-sm font-medium">Interests</legend>
                  <div className="flex flex-wrap gap-2">
                    {(meta?.interests ?? Object.keys(interests) as Profile["interests"]).map((interest) => (
                      <label key={interest} className="flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-sm">
                        <input type="checkbox" name="interests" value={interest} />{interests[interest]}
                      </label>
                    ))}
                  </div>
                </fieldset>
                <div className="space-y-2">
                  <Label htmlFor="institution">Institution</Label>
                  <Input id="institution" name="institution" defaultValue="VIT Vellore" required />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="year">Year of study</Label>
                  <Input id="year" name="year_of_study" type="number" min={1} max={5} placeholder="e.g. 2" required />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="team-size">Team size</Label>
                  <Input id="team-size" name="team_size" type="number" min={1} max={6} defaultValue={1} required />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="window">Search window (days)</Label>
                  <Input id="window" name="window_days" type="number" min={1} defaultValue={meta?.default_window_days ?? 60} required />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="region">Preferred location (optional)</Label>
                  <Input id="region" name="region" placeholder="e.g. Tamil Nadu" />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="eligibility">Eligible for women-only events (optional)</Label>
                  <select id="eligibility" name="women_only_ok" className="h-9 w-full rounded-md border bg-background px-2 text-sm">
                    <option value="unknown">Prefer not to say</option>
                    <option value="yes">Yes</option><option value="no">No</option>
                  </select>
                </div>
                <fieldset className="space-y-2 sm:col-span-2">
                  <legend className="text-sm font-medium">Preferred modes</legend>
                  <div className="flex flex-wrap gap-4">
                    {(meta?.modes ?? initialModes).filter((mode) => mode !== "not stated").map((mode) => (
                      <label key={mode} className="flex items-center gap-2 text-sm">
                        <input type="checkbox" name="mode_pref" value={mode} defaultChecked />{modes[mode]}
                      </label>
                    ))}
                  </div>
                </fieldset>
                <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
                  <Button type="submit" disabled={state.running}>
                    <Search className="mr-2 h-4 w-4" aria-hidden />Find events
                  </Button>
                  {state.runId && <Button type="submit" value="rerank" variant="outline" disabled={state.running}>Re-rank results</Button>}
                </div>
                {(formError || state.error) && <p className="text-sm text-destructive sm:col-span-2" role="alert">{formError || state.error}</p>}
              </form>
            </CardContent>
          </Card>
          <Results runId={state.runId} result={state.result} running={state.running} />
        </div>

        <Card id="activity" className="scroll-mt-4 shadow-sm">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base"><Activity className="h-4 w-4 text-muted-foreground" aria-hidden /> Source activity</CardTitle>
            <CardDescription role="status">
              {state.error ? (state.result ? "Last action failed" : "Search interrupted") :
                state.result && !state.running ? "Search complete" :
                state.stage ? stages[state.stage] ?? state.stage : state.running ? "Starting search" : "No search started"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="divide-y text-sm">
              {sourceList.map((source) => {
                const progress = state.sourceProgress[source];
                const report = state.result?.sources.find((item) => item.source === source) ?? progress?.report;
                return (
                  <li key={source} className="space-y-1 py-2">
                    <div className="flex justify-between gap-2">
                      <span>{sourceNames[source] ?? source}</span>
                      <span className={report && !report.ok ? "text-xs text-destructive" : "text-xs text-muted-foreground"}>
                        {report ? report.ok ? `${report.events_found} found` : "Failed" :
                          progress?.discovered !== undefined ? `${progress.discovered} found` : progress?.started ? "Running" : "Idle"}
                      </span>
                    </div>
                    {report && <p className="break-words text-xs text-muted-foreground">
                      {report.tool_used} · {(report.ms / 1000).toFixed(1)} s{report.fallback_used ? " · fallback" : ""}
                      {report.error && <><br />{report.error}</>}
                    </p>}
                  </li>
                );
              })}
            </ul>
            {calls !== undefined && <p className="border-t pt-3 text-xs text-muted-foreground">
              {typeof calls === "number" ? `TinyFish calls: ${calls}` :
                `Search ${calls.search} · URLs fetched ${calls.fetch_urls} · Agent ${calls.agent}`}
            </p>}
            {state.tools.length > 0 && <details className="mt-3 border-t pt-3 text-sm">
              <summary className="cursor-pointer">Tool trace ({state.tools.length})</summary>
              <ol className="mt-2 max-h-64 space-y-2 overflow-auto text-xs text-muted-foreground">
                {state.tools.map((call, index) => <li key={index} className="break-all">
                  <strong>{call.tool}</strong> · {call.ms} ms · {call.ok ? "OK" : "Failed"}<br />
                  {call.target}{call.error && <><br />{call.error}</>}
                </li>)}
              </ol>
            </details>}
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
}
