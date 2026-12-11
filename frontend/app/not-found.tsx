"use client";

import Link from "next/link";
import { ArrowLeft, Moon, Paperclip, Sun } from "lucide-react";
import { Logo } from "@/components/Logo";
import { useTheme } from "@/hooks/useTheme";

export default function NotFound() {
  const { toggle } = useTheme();

  return (
    <div className="auth-page min-h-screen bg-background text-text-primary">
      <header className="auth-header">
        <Link href="/" aria-label="TrackHire AI home"><Logo /></Link>
        <button
          type="button"
          className="icon-button"
          aria-label="Toggle color theme"
          onClick={toggle}
        >
          <Sun className="hidden dark:block" aria-hidden />
          <Moon className="dark:hidden" aria-hidden />
        </button>
      </header>
      <main className="auth-main paper-edge grid place-items-center text-center">
        <div className="py-10 sm:pl-16 sm:pb-24">
          <div
            aria-hidden="true"
            className="font-display flex items-center justify-center gap-[0.08em] text-[clamp(5rem,23vw,10rem)] leading-none"
          >
            4
            <span className="relative grid h-[1em] w-[0.77em] -rotate-6 place-items-center rounded-[0.035em] border border-border bg-surface-raised text-primary-600 shadow-md">
              <Paperclip className="absolute -top-[0.1em] right-[0.05em] size-[0.29em] -rotate-45" strokeWidth={1.6} />
              <span className="translate-y-[0.1em]">0</span>
            </span>
            4
          </div>
          <h1 className="font-display mt-10 text-[clamp(2rem,6vw,3.5rem)] leading-tight tracking-[-0.04em]">
            <span className="sr-only">404: </span>Page not found
          </h1>
          <p className="mx-auto mt-2 max-w-sm text-balance text-text-secondary">
            This link may be out of date, or the address might be incorrect.
          </p>
          <Link href="/" className="button-primary mt-7">
            <ArrowLeft size={17} aria-hidden /> Back home
          </Link>
        </div>
      </main>
    </div>
  );
}
