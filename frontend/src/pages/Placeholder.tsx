import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Clock, Flag } from 'lucide-react';
import { PageHeader } from '../components/ui';

export default function Placeholder({
  phase,
  title,
  description,
  upcoming,
  ready,
}: {
  phase: string;
  title: string;
  description: string;
  upcoming: string[];
  ready: string[];
}) {
  return (
    <div>
      <PageHeader title={title} subtitle={description} />
      <div className="card overflow-hidden">
        <div className="border-b border-slate-200 bg-gradient-to-r from-brand-50 to-transparent px-5 py-4 dark:border-slate-800 dark:from-brand-500/10">
          <span className="chip bg-brand-100 text-brand-700 dark:bg-brand-500/20 dark:text-brand-200">
            <Flag className="h-3.5 w-3.5" /> {phase} · not built yet
          </span>
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
            This module is part of the RepoPilot roadmap and will ship in an upcoming phase. Nothing here is simulated — what you
            see on other pages is live data from your local projects.
          </p>
        </div>
        <div className="grid gap-6 p-5 sm:grid-cols-2">
          <div>
            <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
              <Clock className="h-4 w-4 text-slate-400" /> Planned for {phase}
            </h3>
            <ul className="space-y-2 text-sm text-slate-600 dark:text-slate-300">
              {upcoming.map((item) => (
                <li key={item} className="flex gap-2">
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500" />
                  {item}
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
              <CheckCircle2 className="h-4 w-4 text-emerald-500" /> Available today
            </h3>
            <ul className="space-y-2 text-sm text-slate-600 dark:text-slate-300">
              {ready.map((item) => (
                <li key={item} className="flex gap-2">
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-500" />
                  {item}
                </li>
              ))}
            </ul>
            <Link to="/projects" className="btn-secondary mt-4">
              Go to My Projects <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
