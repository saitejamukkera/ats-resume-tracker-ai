"use client";
import { PaperLoading } from "@/components/ui/PaperState";

import { useEffect, useRef, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "../../../src/context/AuthContext";

function OAuthCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { refreshUser } = useAuth();
  const handledRef = useRef(false);

  useEffect(() => {
    if (handledRef.current) return;
    const token = searchParams.get("token");

    if (typeof window !== "undefined" && token) {
      window.history.replaceState({}, "", "/oauth2/callback");
    }

    if (token) {
      handledRef.current = true;
      refreshUser().then((success) => {
        router.replace(success ? "/dashboard" : "/login");
      });
    } else {
      router.replace("/login");
    }
  }, [router, refreshUser, searchParams]);

  return <PaperLoading title="Completing sign-in…" />;
}

export default function OAuthCallbackPage() {
  return (
    <main className="auth-page grid min-h-screen place-items-center bg-background">
      <Suspense fallback={<PaperLoading title="Completing sign-in…" />}>
        <OAuthCallbackContent />
      </Suspense>
    </main>
  );
}
