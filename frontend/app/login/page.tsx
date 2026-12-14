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
        <CardContent className="space-y-5">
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
            Send verification code
          </Button>
          <div className="grid gap-2 border-t pt-4">
            <Label htmlFor="verification-code">Verification code</Label>
            <Input
              id="verification-code"
              name="verification-code"
              type="text"
              autoComplete="one-time-code"
              spellCheck={false}
              disabled
              aria-describedby="login-status"
            />
            <Button className="mt-1 w-full" type="button" disabled aria-describedby="login-status">
              Verify and sign in
            </Button>
          </div>
          <p id="login-status" className="text-sm text-muted-foreground">
            Email verification is not connected yet.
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
