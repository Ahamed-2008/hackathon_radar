import type { Metadata } from "next";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { isSignedIn, sessionCookie } from "@/lib/auth";
import LoginForm from "./login-form";

export const metadata: Metadata = { title: "Sign in | Hackathon Radar" };

export default function LoginPage() {
  if (isSignedIn(cookies().get(sessionCookie)?.value)) redirect("/dashboard");

  return (
    <main className="grid min-h-screen place-items-center bg-muted/40 p-4">
      <Card className="w-full max-w-sm shadow-sm">
        <CardHeader>
          <p className="text-sm text-muted-foreground">Hackathon Radar</p>
          <h1 className="text-2xl font-semibold tracking-tight">Sign in with email</h1>
        </CardHeader>
        <CardContent><LoginForm /></CardContent>
      </Card>
    </main>
  );
}
