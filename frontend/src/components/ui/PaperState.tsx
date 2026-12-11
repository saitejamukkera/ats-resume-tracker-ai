import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowRight, FileText, Mail, Paperclip, type LucideIcon } from "lucide-react";

function PaperMark({ icon: Icon }: { icon?: LucideIcon }) {
  return (
    <div aria-hidden="true" className="relative mb-7 h-20 w-16 text-primary-600">
      <div className="absolute inset-0 translate-x-1 rotate-6 rounded border border-border bg-background" />
      <div className="absolute inset-0 grid -rotate-6 place-items-center rounded border border-border bg-surface-raised shadow-sm">
        <Paperclip size={23} strokeWidth={1.6} className="absolute -top-2 right-1 -rotate-45" />
        {Icon ? (
          <Icon size={28} strokeWidth={1.45} className="mt-2" />
        ) : (
          <div className="mt-2 grid w-9 gap-1.5">
            <span className="paper-line" />
            <span className="paper-line [animation-delay:180ms]" />
            <span className="paper-line w-2/3 [animation-delay:360ms]" />
          </div>
        )}
      </div>
    </div>
  );
}

export function PaperLoading({ title, detail, compact = false }: {
  title: string;
  detail?: string;
  compact?: boolean;
}) {
  return (
    <div role="status" aria-atomic="true" className={`flex flex-col items-center justify-center px-5 py-10 text-center ${compact ? "h-full" : "min-h-[60vh]"}`}>
      <PaperMark />
      <p className="font-display max-w-lg text-balance text-2xl leading-tight tracking-tight text-text-primary sm:text-3xl">{title}</p>
      {detail && <p className="mt-2 max-w-sm text-balance text-sm text-text-secondary">{detail}</p>}
    </div>
  );
}

export function EmptyState({ icon, title, detail, children }: {
  icon: LucideIcon;
  title: string;
  detail: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex h-full flex-col items-center justify-center px-5 py-12 text-center">
      <PaperMark icon={icon} />
      <h2 className="font-display text-balance text-3xl leading-tight tracking-tight text-text-primary sm:text-4xl">{title}</h2>
      <p className="mt-2 max-w-sm text-balance text-text-secondary">{detail}</p>
      {children && <div className="mt-6">{children}</div>}
    </div>
  );
}

export function EmptyDocument({ coverLetter = false }: { coverLetter?: boolean }) {
  return (
    <div className="empty-document">
      <EmptyState
        icon={coverLetter ? Mail : FileText}
        title={coverLetter ? "No cover letter yet" : "No resume yet"}
        detail={coverLetter
          ? "Add your profile details in Settings to personalize future cover letters."
          : "Start a new application with a job description to generate a tailored resume."}
      >
        <Link className="button-secondary" href={coverLetter ? "/settings" : "/new"}>
          {coverLetter ? "Open Settings" : "New Application"} <ArrowRight size={16} aria-hidden />
        </Link>
      </EmptyState>
    </div>
  );
}
