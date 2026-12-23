import { Link } from 'react-router-dom';
import { ArrowLeft, Compass } from 'lucide-react';

export default function NotFoundPage() {
  return (
    <section className="card mx-auto mt-8 max-w-xl p-8 text-center sm:mt-16 sm:p-10">
      <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
        <Compass className="h-7 w-7" />
      </div>
      <p className="mono mt-5 text-xs font-semibold uppercase tracking-[0.2em] text-brand-600 dark:text-brand-300">404 · Route not found</p>
      <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900 dark:text-white">This workspace path is missing</h1>
      <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-500 dark:text-slate-400">The page may have moved or the address may be incomplete. Return to the dashboard to continue working.</p>
      <Link to="/" className="btn-primary mt-6"><ArrowLeft className="h-4 w-4" /> Back to dashboard</Link>
    </section>
  );
}
