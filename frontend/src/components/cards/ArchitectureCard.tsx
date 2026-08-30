import type { ArchResult } from '../../types';
import { cn } from '../../lib/utils';

function Badge({ label, color = 'blue' }: { label: string; color?: 'blue' | 'purple' }) {
  const colorMap = {
    blue: 'bg-blue-100 text-blue-800',
    purple: 'bg-purple-100 text-purple-800',
  };
  return (
    <span
      className={`inline-block rounded px-2 py-0.5 text-xs font-medium mr-1 mb-1 ${colorMap[color]}`}
    >
      {label}
    </span>
  );
}

export function ArchitectureCard({ data }: { data: ArchResult }) {
  return (
    <section className="rounded-2xl border border-border bg-card p-6 shadow-sm hover:border-border-hover transition-colors duration-200">
      <h2 className="mb-4 text-xl font-bold text-gray-900">Architecture</h2>

      {/* App type + pattern - prominent display */}
      <div className="mb-5">
        <p className="text-sm font-medium uppercase tracking-wider text-gray-500 mb-2">
          Application Type
        </p>
        <span className="text-2xl font-bold text-gray-900">{data.app_type}</span>
        {data.architecture_pattern && (
          <p className="mt-2 text-sm text-gray-400">{data.architecture_pattern}</p>
        )}
      </div>

      {/* Tech stack chips */}
      {data.tech_stack.length > 0 && (
        <div className="mb-5">
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">Tech Stack</p>
          <div className="flex flex-wrap gap-2">
            {data.tech_stack.map((t) => (
              <span
                key={t}
                className="inline-flex items-center rounded-full bg-gray-100 px-3 py-1.5 text-xs font-medium text-gray-700"
              >
                {t}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Flow summary */}
      {data.flow_summary && (
        <div className="mb-5">
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Request Flow
          </p>
          <p className="text-sm text-gray-600 leading-relaxed">{data.flow_summary}</p>
        </div>
      )}

      {/* Entry points */}
      {data.entry_points.length > 0 && (
        <div>
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Entry Points
          </p>
          <ul className="space-y-1">
            {data.entry_points.map((ep) => (
              <li key={ep} className="font-mono text-sm text-gray-600">
                {ep}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Modules with responsibilities */}
      {data.modules.length > 0 && (
        <div>
          <p className="text-sm font-medium text-gray-500 mb-3 uppercase tracking-wider">
            Key Modules
          </p>
          <div className="space-y-3">
            {data.modules.map((m) => (
              <div
                key={m.path}
                className="rounded-md bg-gray-50 p-3 border-border hover:border-border-hover transition-colors duration-150"
              >
                <div className="flex justify-between items-start mb-1">
                  <span className="font-medium text-gray-900">{m.name}</span>
                  <span className="text-xs text-gray-400">{m.path}</span>
                </div>
                <p className="text-sm text-gray-500">{m.responsibility}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}