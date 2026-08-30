import type { DepResult } from '../../types';
import { cn } from '../../lib/utils';

export function DependenciesCard({ data }: { data: DepResult }) {
  return (
    <section className="rounded-2xl border border-border bg-card p-6 shadow-sm hover:border-border-hover transition-colors duration-200">
      <h2 className="mb-4 text-xl font-bold text-gray-900">Dependencies</h2>

      {/* Detected patterns */}
      {data.patterns_detected.length > 0 && (
        <div className="mb-5">
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Detected Patterns
          </p>
          <div className="flex flex-wrap gap-2">
            {data.patterns_detected.map((p) => (
              <span
                key={p}
                className="inline-flex items-center rounded-full bg-gray-100 px-3 py-1.5 text-xs font-medium text-gray-700"
              >
                {p}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Runtime dependencies */}
      {data.external_deps.length > 0 && (
        <div className="mb-5">
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Runtime Dependencies
          </p>
          <ul className="space-y-1">
            {data.external_deps.map((d) => (
              <li key={d} className="font-mono text-sm text-gray-600">
                {d}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Development dependencies */}
      {data.dev_deps.length > 0 && (
        <div>
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Dev Dependencies
          </p>
          <ul className="space-y-1">
            {data.dev_deps.map((d) => (
              <li key={d} className="font-mono text-sm text-gray-600">
                {d}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Central / pivotal modules */}
      {data.central_modules.length > 0 && (
        <div>
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Central / Pivotal Modules
          </p>
          <ul className="space-y-1">
            {data.central_modules.map((m) => (
              <li key={m} className="font-mono text-sm text-gray-600">
                {m}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Internal relationships */}
      {data.internal_relationships.length > 0 && (
        <div>
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Internal Relationships
          </p>
          <div className="space-y-2 max-h-48 overflow-y-auto">
            {data.internal_relationships.map((r, i) => (
              <div
                key={i}
                className="flex items-center gap-2 rounded-sm bg-gray-50 p-2 text-xs text-gray-600"
              >
                <span className="font-mono truncate">{r.from_module}</span>
                <span className="text-gray-400">→</span>
                <span className="font-mono truncate">{r.to_module}</span>
                <span className="text-gray-400 italic">({r.relationship})</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}