import Link from "next/link";
import { ArrowLeft, Compass, FileQuestion } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";

export default function NotFoundPage() {
  return (
    <main className="min-h-screen bg-pearl flex items-center justify-center p-6">
      <div className="max-w-md w-full rounded-2xl border border-borderSubtle bg-surface p-8 shadow-sheet text-center space-y-4">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-cobalt-50 text-cobalt-600 border border-cobalt-100">
          <FileQuestion className="h-6 w-6" />
        </div>
        <div className="text-xs font-mono uppercase tracking-wider text-slateMuted">Error 404</div>
        <h1 className="text-xl font-semibold tracking-tight text-ink">Page not found</h1>
        <p className="text-sm text-slateMuted leading-relaxed">
          The workspace route or composition URL you requested does not exist or has been removed.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-2.5 pt-2">
          <Link href="/" className={buttonVariants({ variant: "outline" })}>
            <ArrowLeft className="h-4 w-4" />
            Home &amp; Main Tour
          </Link>
          <Link href="/dashboard" className={buttonVariants({ variant: "default" })}>
            <Compass className="h-4 w-4" />
            Open Studio Workspace
          </Link>
        </div>
      </div>
    </main>
  );
}
