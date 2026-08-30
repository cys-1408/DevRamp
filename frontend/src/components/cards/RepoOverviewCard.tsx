import type { RepoOverviewResult } from '../../types';
import { cn } from '../../lib/utils';

export function RepoOverviewCard({ data }: { data: RepoOverviewResult }) {
  const langEntries = Object.entries(data.languages);
  const totalLanguages = langEntries.length;

  return (
    <section className="rounded-2xl border border-border bg-card p-6 shadow-sm hover:border-border-hover transition-colors duration-200">
      <h2 className="mb-4 text-xl font-bold text-gray-900">Repository Overview</h2>

      {/* Summary stats row */}
      <div className="grid grid-cols-2 gap-4 mb-6">
        <div>
          <p className="text-3xl font-extrabold text-gray-900">{data.total_files}</p>
          <p className="text-sm text-gray-500">Files</p>
        </div>
        <div>
          <p className="text-3xl font-extrabold text-gray-900">{totalLanguages}</p>
          <p className="text-sm text-gray-500">Languages</p>
        </div>
      </div>

      {/* Language distribution */}
      {totalLanguages > 0 && (
        <div className="mb-6">
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">Languages</p>
          <div className="flex gap-2 flex-wrap">
            {langEntries.map(([lang, count]) => (
              <span
                key={lang}
                className="inline-flex items-center rounded-full bg-gray-100 px-3 py-1.5 text-xs font-medium text-gray-700"
              >
                {lang}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Entry points */}
      {data.entry_points.length > 0 && (
        <div className="mb-6">
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">Entry Points</p>
          <ul className="space-y-1">
            {data.entry_points.map((ep) => (
              <li key={ep} className="font-mono text-sm text-gray-600">
                {ep}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Important files */}
      {data.manifest_files.length > 0 && (
        <div>
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">Important Files</p>
          <ul className="space-y-1">
            {data.manifest_files.slice(0, 8).map((f) => (
              <li key={f} className="font-mono text-xs text-gray-500">
                {f}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
