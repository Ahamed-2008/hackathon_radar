import { NextResponse } from "next/server";
import { authOrigin, cookieOptions, sessionCookie, verifyCode } from "@/lib/auth";

export async function POST(request: Request) {
  if (request.headers.get("origin") !== authOrigin()) {
    return NextResponse.json({ error: "Invalid request origin." }, { status: 403 });
  }

  const body = await request.json().catch(() => null);
  const { challenge, code } = body ?? {};
  if (typeof challenge !== "string" || !/^[\w-]{32}$/.test(challenge) ||
      typeof code !== "string" || !/^\d{6}$/.test(code)) {
    return NextResponse.json({ error: "Enter the six-digit code." }, { status: 400 });
  }

  const token = verifyCode(challenge, code);
  if (!token) {
    return NextResponse.json({ error: "That code is invalid or has expired. Try again or request a new code." }, { status: 401 });
  }

  const response = NextResponse.json({ ok: true }, { headers: { "Cache-Control": "no-store" } });
  response.cookies.set(sessionCookie, token, cookieOptions());
  return response;
}
