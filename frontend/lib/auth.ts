import { createHmac, randomBytes, randomInt, timingSafeEqual } from "node:crypto";

const minute = 60_000;
const codeLifetime = 10 * minute;
const sessionLifetime = 8 * 60 * minute;
export const sessionCookie = "radar_session";

type Challenge = { digest: Buffer; expires: number; attempts: number; sent: boolean };
type AuthState = {
  key: Buffer;
  challenges: Map<string, Challenge>;
  sessions: Map<string, number>;
  sends: { email: string; time: number }[];
};

const runtime = globalThis as typeof globalThis & { radarAuth?: AuthState };
const auth = runtime.radarAuth ??= {
  key: randomBytes(32),
  challenges: new Map(),
  sessions: new Map(),
  sends: [],
};

function digest(challenge: string, code: string) {
  return createHmac("sha256", auth.key).update(challenge + ":" + code).digest();
}

export function authOrigin() {
  return process.env.RADAR_AUTH_ORIGIN || "http://localhost:3000";
}

export function cookieOptions() {
  return {
    httpOnly: true, sameSite: "lax" as const, path: "/",
    secure: authOrigin().startsWith("https://"), maxAge: sessionLifetime / 1000,
  };
}

export function isSignedIn(session: string | undefined) {
  return Boolean(session && (auth.sessions.get(session) ?? 0) > Date.now());
}

export function signOut(session: string | undefined) {
  if (session) auth.sessions.delete(session);
}

export async function sendCode(email: string, previousChallenge?: string) {
  const apiKey = process.env.RESEND_API_KEY;
  const from = process.env.RADAR_AUTH_FROM;
  if (!apiKey || !from) return { error: "Email sign-in is not configured.", status: 503 };

  const now = Date.now();
  auth.sends = auth.sends.filter((item) => item.time > now - 60 * minute);
  const recent = auth.sends.filter((item) => item.email === email);
  if (auth.sends.length >= 120 || recent.some((item) => item.time > now - minute) ||
      recent.filter((item) => item.time > now - 15 * minute).length >= 3) {
    return { error: "Too many requests. Wait a few minutes and try again.", status: 429 };
  }

  for (const [id, challenge] of Array.from(auth.challenges)) {
    if (challenge.expires <= now) auth.challenges.delete(id);
  }

  const id = randomBytes(24).toString("base64url");
  const code = randomInt(1_000_000).toString().padStart(6, "0");
  const challenge = { digest: digest(id, code), expires: now + codeLifetime, attempts: 5, sent: false };
  auth.challenges.set(id, challenge);
  auth.sends.push({ time: now, email });

  try {
    const response = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        from, to: [email], subject: "Your Hackathon Radar sign-in code",
        text: `Your Hackathon Radar verification code is ${code}. It expires in 10 minutes. If you did not request it, you can ignore this email.`,
      }),
      signal: AbortSignal.timeout(10_000),
    });
    if (!response.ok) throw new Error("Email delivery failed");
    challenge.sent = true;
    if (previousChallenge) auth.challenges.delete(previousChallenge);
    return { challenge: id };
  } catch {
    auth.challenges.delete(id);
    return { error: "Could not send a code. Try again shortly.", status: 502 };
  }
}

export function verifyCode(id: string, code: string) {
  const now = Date.now();
  const challenge = auth.challenges.get(id);
  if (!challenge?.sent || challenge.expires <= now) return undefined;

  if (!timingSafeEqual(challenge.digest, digest(id, code))) {
    challenge.attempts -= 1;
    if (challenge.attempts <= 0) auth.challenges.delete(id);
    return undefined;
  }

  auth.challenges.delete(id);
  for (const [token, expires] of Array.from(auth.sessions)) {
    if (expires <= now) auth.sessions.delete(token);
  }
  const token = randomBytes(32).toString("base64url");
  auth.sessions.set(token, now + sessionLifetime);
  return token;
}
