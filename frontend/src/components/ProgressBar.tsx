import type { AnalysisStage } from '../types';
import { cn } from '../lib/utils';

const STATUS_ICON: Record<AnalysisStage['status'], string> = {
  waiting: '○',
  analyzing: '⏳',
  complete: '✓',
  error: '✗',
};

const STATUS_COLOR: Record<AnalysisStage['status'], string> = {
  waiting: 'text-gray-400',
  analyzing: 'text-blue-600 font-semibold',
  complete: 'text-green-600 font-semibold',
  error: 'text-red-600 font-semibold',
};

export function ProgressBar({ stages }: { stages: AnalysisStage[] }) {
  const completed = stages.filter((s) => s.status === 'complete').length;
  const total = stages.length;
  const pct = total > 0 ? Math.round((completed / total) * 100) : 0;

  return (
    <div className="rounded-2xl border border-border bg-card p-6 shadow-sm">
      <div className="mb-4">
        {/* Progress track */}
        <div className="h-2 w-full rounded-full bg-gray-200 overflow-hidden">
          <div
            className="h-full rounded-full bg-primary-500 transition-colors duration-500 ease-out"
            style={{ width: `${pct}%` }}
            role="progressbar"
            aria-valuenow={pct}
            aria-valuemin={0}
            aria-valuemax={100}
          />
        </div>

        {/* Stage list */}
        <ul className="mt-4 flex space-x-2">
          {stages.map((stage) => (
            <li
              key={stage.key}
              className={cn(
                'flex-1 py-2 text-sm flex items-center justify-center',
                STATUS_COLOR[stage.status],
                'rounded-md'
              )}
            >
              <span>{stage.label}</span>
              <span aria-label={stage.status}>{STATUS_ICON[stage.status]}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}