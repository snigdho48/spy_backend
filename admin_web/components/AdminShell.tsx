"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, logout, type StaffUser } from "@/lib/api";

const NAV = [
  { href: "/", label: "Overview" },
  { href: "/users", label: "Users" },
  { href: "/workspaces", label: "Workspaces" },
  { href: "/packages", label: "Packages" },
  { href: "/features", label: "Features" },
];

export function AdminShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<StaffUser | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const token = localStorage.getItem("spy_admin_access");
    if (!token) {
      router.replace("/login");
      return;
    }
    api<{ user: StaffUser }>("/admin/session/")
      .then((data) => setUser(data.user))
      .catch((err: Error) => {
        setError(err.message);
        router.replace("/login");
      });
  }, [router]);

  if (!user) {
    return <div className="center muted">{error || "Checking staff session…"}</div>;
  }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <p>Spy Love</p>
          <h1>Admin panel</h1>
        </div>
        <nav className="nav">
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={pathname === item.href ? "active" : ""}
            >
              {item.label}
            </Link>
          ))}
        </nav>
        <div className="sidebar-foot">
          <p>{user.full_name || user.email}</p>
          <p className="muted">{user.email}</p>
          <button
            className="linkish"
            onClick={() => {
              void logout().finally(() => router.replace("/login"));
            }}
          >
            Sign out
          </button>
        </div>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}
