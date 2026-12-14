import { Activity, CalendarDays, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import DashboardLayout from "./DashboadLayout";

const sources = ["Devfolio", "Unstop", "Luma", "Devpost", "MLH", "CTFtime"];
const selectClass = "h-10 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

export default function DashboardPage() {
  return (
    <DashboardLayout>
      <header className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">Find hackathons</h1>
        <p className="mt-1 text-sm text-muted-foreground">Find upcoming events that fit your interests and student profile.</p>
      </header>

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_17rem]">
        <div className="min-w-0 space-y-5">
          <Card id="search" className="scroll-mt-4 shadow-sm">
            <CardHeader>
              <CardTitle className="text-base">Search profile</CardTitle>
              <CardDescription>Set your interests, team size, and search window.</CardDescription>
            </CardHeader>
            <CardContent>
              <form className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2 sm:col-span-2">
                  <Label htmlFor="interests">Interests</Label>
                  <Input id="interests" placeholder="e.g. AI, web development, security" required />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="institution">Institution</Label>
                  <Input id="institution" defaultValue="VIT Vellore" required />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="year">Year of study</Label>
                  <Input id="year" type="number" min={1} step={1} placeholder="e.g. 2" required />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="team-size">Team size</Label>
                  <Input id="team-size" type="number" min={1} step={1} defaultValue={1} required />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="window">Search window (days)</Label>
                  <Input id="window" type="number" min={1} step={1} defaultValue={60} required />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="mode">Event mode</Label>
                  <select id="mode" className={selectClass}>
                    <option>Any mode</option>
                    <option>Online</option>
                    <option>Hybrid</option>
                    <option>On-site</option>
                  </select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="region">Preferred location (optional)</Label>
                  <Input id="region" placeholder="e.g. Tamil Nadu" />
                </div>
                <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
                  <Button type="button" disabled aria-describedby="search-status">
                    <Search className="mr-2 h-4 w-4" aria-hidden /> Find events
                  </Button>
                  <p id="search-status" className="text-sm text-muted-foreground">Live search isn’t connected yet.</p>
                </div>
              </form>
            </CardContent>
          </Card>

          <Card id="results" className="scroll-mt-4 shadow-sm">
            <CardHeader>
              <CardTitle className="text-base">Results</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="rounded-md border border-dashed p-8 text-center">
                <CalendarDays className="mx-auto mb-2 h-5 w-5 text-muted-foreground" aria-hidden />
                <p className="text-sm text-muted-foreground">Events will appear here after a live search.</p>
              </div>
            </CardContent>
          </Card>
        </div>

        <Card id="activity" className="scroll-mt-4 shadow-sm">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Activity className="h-4 w-4 text-muted-foreground" aria-hidden /> Source activity
            </CardTitle>
            <CardDescription>No search started</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="divide-y text-sm">
              {sources.map((source) => (
                <li key={source} className="flex items-center justify-between gap-2 py-2">
                  <span>{source}</span><span className="text-xs text-muted-foreground">Idle</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
}
