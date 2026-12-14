"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

async function authRequest(path: string, payload: Record<string, string | undefined>) {
  const response = await fetch(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(data?.error || "Sign-in failed. Try again.");
  return data;
}

export default function LoginForm() {
  const [email, setEmail] = useState("");
  const [challenge, setChallenge] = useState<string>();
  const [code, setCode] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function run(action: () => Promise<void>) {
    setPending(true);
    setError("");
    setNotice("");
    try {
      await action();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Sign-in failed. Try again.");
    } finally {
      setPending(false);
    }
  }

  async function send() {
    const data = await authRequest("/api/auth/start", { email, challenge });
    if (typeof data?.challenge !== "string") throw new Error("Could not start verification.");
    setChallenge(data.challenge);
    setCode("");
    setNotice("Check your inbox for a six-digit code.");
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    if (!challenge) {
      void run(send);
      return;
    }
    void run(async () => {
      await authRequest("/api/auth/verify", { challenge, code });
      window.location.assign("/dashboard");
    });
  }

  return (
    <form className="space-y-4" onSubmit={submit} aria-busy={pending}>
      {challenge ? (
        <div className="grid gap-2">
          <p className="break-all text-sm text-muted-foreground">Code sent to {email.trim()}.</p>
          <Label htmlFor="verification-code">Verification code</Label>
          <Input id="verification-code" name="verification-code" type="text"
            inputMode="numeric" autoComplete="one-time-code" spellCheck={false}
            pattern="[0-9]{6}" maxLength={6} value={code} autoFocus required
            onChange={(event) => setCode(event.target.value.replace(/[^0-9]/g, ""))} />
        </div>
      ) : (
        <div className="grid gap-2">
          <Label htmlFor="email">Email address</Label>
          <Input id="email" name="email" type="email" autoComplete="email"
            placeholder="you@example.com" maxLength={254} value={email} required
            onChange={(event) => setEmail(event.target.value)} />
        </div>
      )}
      <Button className="w-full" type="submit" disabled={pending}>
        {pending ? "Please wait…" : challenge ? "Verify and sign in" : "Send verification code"}
      </Button>
      {challenge && (
        <div className="flex flex-wrap justify-between gap-1">
          <Button type="button" variant="link" className="px-0" disabled={pending}
            onClick={() => { setChallenge(undefined); setCode(""); setError(""); setNotice(""); }}>
            Change email
          </Button>
          <Button type="button" variant="link" className="px-0" disabled={pending} onClick={() => void run(send)}>
            Resend code
          </Button>
        </div>
      )}
      {notice && <p role="status" className="text-sm text-muted-foreground">{notice}</p>}
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </form>
  );
}
