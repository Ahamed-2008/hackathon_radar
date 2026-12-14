import type { Metadata } from "next";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export const metadata: Metadata = { title: "Sign in | Hackathon Radar" };

export default function LoginPage() {
  return (
    <main className="grid min-h-screen place-items-center bg-muted/40 p-4">
      <Card className="w-full max-w-sm shadow-sm">
        <CardHeader>
          <p className="text-sm text-muted-foreground">Hackathon Radar</p>
          <h1 className="text-2xl font-semibold tracking-tight">Sign in with email</h1>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-2">
            <Label htmlFor="email">Email address</Label>
            <Input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              placeholder="you@example.com"
            />
          </div>
          <Button className="w-full" type="button" disabled aria-describedby="login-status">
            Continue with email
          </Button>
          <p id="login-status" className="text-sm text-muted-foreground">
            Email sign-in is not available yet.
          </p>
        </CardContent>
        <CardFooter>
          <Link href="/dashboard" className="text-sm underline underline-offset-4">
            Back to dashboard
          </Link>
        </CardFooter>
      </Card>
    </main>
  );
}
