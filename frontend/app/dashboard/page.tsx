import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { isSignedIn, sessionCookie } from "@/lib/auth";
import Dashboard from "./dashboard";

export default function DashboardPage() {
  if (!isSignedIn(cookies().get(sessionCookie)?.value)) redirect("/login");
  return <Dashboard />;
}
