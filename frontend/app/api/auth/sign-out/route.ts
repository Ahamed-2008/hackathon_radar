import { NextRequest, NextResponse } from "next/server";
import { authOrigin, cookieOptions, sessionCookie, signOut } from "@/lib/auth";

export async function POST(request: NextRequest) {
  if (request.headers.get("origin") !== authOrigin()) {
    return NextResponse.json({ error: "Invalid request origin." }, { status: 403 });
  }
  signOut(request.cookies.get(sessionCookie)?.value);
  const response = NextResponse.redirect(new URL("/login", authOrigin()), 303);
  response.cookies.set(sessionCookie, "", { ...cookieOptions(), maxAge: 0 });
  return response;
}
