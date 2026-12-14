import { NextResponse } from "next/server";
import { authOrigin, sendCode } from "@/lib/auth";

export async function POST(request: Request) {
  if (request.headers.get("origin") !== authOrigin()) {
    return NextResponse.json({ error: "Invalid request origin." }, { status: 403 });
  }
  const body = await request.json().catch(() => null);
  const email = typeof body?.email === "string" ? body.email.trim().toLowerCase() : "";
  if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return NextResponse.json({ error: "Enter a valid email address." }, { status: 400 });
  }
  const previous = typeof body?.challenge === "string" && /^[\w-]{32}$/.test(body.challenge)
    ? body.challenge : undefined;
  const result = await sendCode(email, previous);
  if (result.error) return NextResponse.json({ error: result.error }, { status: result.status });
  return NextResponse.json({ challenge: result.challenge }, { headers: { "Cache-Control": "no-store" } });
}
