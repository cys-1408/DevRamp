import type { DocResult } from '../../types';

export function DocumentationCard({ data }: { data: DocResult }) {
  return (
    <section className="rounded-2xl border border-border bg-card p-6 shadow-sm hover:border-border-hover transition-colors duration-200">
      <h2 className="mb-4 text-xl font-bold text-gray-900">Documentation</h2>

      {/* Coverage indicators */}
      <div className="mb-5 grid grid-cols-2 gap-3">
        <span
          className={`flex items-center gap-1 font-medium ${
            data.setup_instructions_present ? 'text-green-600' : 'text-red-500'
          }`}
        >
          {data.setup_instructions_present ? '✓' : '✗'}
          Setup Instructions
        </span>
        <span
          className={`flex items-center gap-1 font-medium ${
            data.api_docs_present ? 'text-green-600' : 'text-red-500'
          }`}
        >
          {data.api_docs_present ? '✓' : '✗'}
          API Documentation
        </span>
      </div>

      {/* Available documentation */}
      {data.available_docs.length > 0 && (
        <div className="mb-5">
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Available Documentation
          </p>
          <ul className="space-y-1">
            {data.available_docs.map((doc) => (
              <li key={doc} className="flex items-center gap-1 text-sm text-gray-600">
                <span className="text-green-500">✓</span>
                <span className="font-mono text-gray-800">{doc}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Strengths */}
      {data.strengths.length > 0 && (
        <div className="mb-5">
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Strengths
          </p>
          <ul className="space-y-1">
            {data.strengths.map((s, i) => (
              <li key={i} className="flex items-start gap-1 text-sm text-gray-700">
                <span className="mt-0.5 text-green-500 shrink-0">✓</span>
                <span>{s}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Gaps */}
      {data.gaps.length > 0 && (
        <div>
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Gaps
          </p>
          <ul className="space-y-1">
            {data.gaps.map((g, i) => (
              <li key={i} className="flex items-start gap-1 text-sm text-gray-700">
                <span className="mt-0.5 text-yellow-500 shrink-0">⚠</span>
                <span>{g}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Recommendations */}
      {data.recommendations.length > 0 && (
        <div>
          <p className="text-sm font-medium text-gray-500 mb-2 uppercase tracking-wider">
            Recommendations
          </p>
          <ul className="space-y-1">
            {data.recommendations.map((r, i) => (
              <li key={i} className="flex items-start gap-1 text-sm text-gray-700">
                <span className="mt-0.5 text-blue-500 shrink-0">→</span>
                <span>{r}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
