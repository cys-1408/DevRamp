import type { RoadmapResult } from '../../types';

export function RoadmapCard({ data }: { data: RoadmapResult }) {
  return (
    <section className="rounded-2xl border border-border bg-card p-6 shadow-lg shadow-border hover:border-border-hover transition-colors duration-200">
      <h2 className="mb-5 text-xl font-bold text-gray-900">Onboarding Roadmap</h2>

      {/* Recommended starting point */}
      {data.recommended_starting_point && (
        <div className="mb-5 rounded-xl bg-primary-50 border border-primary-200 p-4">
          <p className="text-sm font-medium uppercase tracking-wider text-primary-600 mb-1">
            Recommended Starting Point
          </p>
          <p className="text-base text-gray-800">{data.recommended_starting_point}</p>
        </div>
      )}

      {/* Concepts to understand first */}
      {data.concepts_to_understand.length > 0 && (
        <div className="mb-5">
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Concepts to Understand First
          </p>
          <ul className="space-y-1">
            {data.concepts_to_understand.map((c, i) => (
              <li key={i} className="flex items-start gap-1 text-sm text-gray-600">
                <span className="text-blue-500 shrink-0 font-mono">•</span>
                <span>{c}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Learning path - emphasized */}
      {data.learning_steps.length > 0 && (
        <div>
          <p className="text-sm font-medium text-gray-500 mb-3 uppercase tracking-wider">
            Learning Path
          </p>
          <ol className="space-y-4">
            {data.learning_steps.map((step) => (
              <li key={step.order} className="flex gap-3">
                <span
                  className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary-100 text-xs font-bold text-primary-700"
                >
                  {step.order}
                </span>
                <div className="flex-1">
                  <p className="text-sm font-medium text-gray-900">{step.title}</p>
                  <p className="mt-0.5 text-xs text-gray-500">{step.description}</p>
                  {step.files_to_read.length > 0 && (
                    <div className="mt-1 text-xs">
                      {step.files_to_read.map((f) => (
                        <span
                          key={f}
                          className="inline-block rounded bg-gray-100 px-1.5 py-0.5 font-mono text-gray-400 mr-1 mb-1"
                        >
                          {f}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}

      {/* Recommended first contribution - highlighted as the payoff */}
      <div className="mt-5 pt-5 border-t border-border bg-primary-50">
        <p className="text-sm font-medium uppercase tracking-wider text-primary-600 mb-2">
          Recommended First Contribution
        </p>
        <div className="flex items-start gap-3">
          <div className="flex-shrink-0 rounded-full bg-primary-100 w-8 h-8 flex items-center justify-center text-xs font-bold text-primary-700">
            +
          </div>
          <div>
            <p className="font-medium text-gray-900">{data.first_contribution}</p>
            <p className="text-xs text-gray-500">{data.why_first_contribution}</p>
          </div>
        </div>
      </div>
    </section>
  );
}