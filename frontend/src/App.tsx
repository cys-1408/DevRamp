import { useAnalysis } from './hooks/useAnalysis';
import { RepoInput } from './components/RepoInput';
import { ProgressBar } from './components/ProgressBar';
import { ErrorBanner } from './components/ErrorBanner';
import { RepoOverviewCard } from './components/cards/RepoOverviewCard';
import { ArchitectureCard } from './components/cards/ArchitectureCard';
import { DependenciesCard } from './components/cards/DependenciesCard';
import { DocumentationCard } from './components/cards/DocumentationCard';
import { RoadmapCard } from './components/cards/RoadmapCard';

export default function App() {
  const { results, stages, status, error, start } = useAnalysis();

  const isRunning = status === 'running';
  const hasStarted = status !== 'idle';

  return (
    <div className="min-h-screen bg-gray-50 antialiased">
      <div className="max-w-7xl mx-auto p-4 sm:p-6">
        <header className="text-center mb-8 animate-fade-in">
          <h1 className="text-4xl sm:text-5xl font-bold text-gray-900 tracking-tight">
            DevRamp
          </h1>
          <p className="mt-2 text-lg text-gray-600 max-w-2xl mx-auto leading-relaxed">
            Understand unfamiliar codebases faster.
          </p>
        </header>

        <main className="space-y-6">
          {/* Repository analysis input */}
          <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm animate-fade-in" delay="150ms">
            <RepoInput onStart={start} isRunning={isRunning} />
          </div>

          {/* Progress bar — shown once analysis has started */}
          {hasStarted && (
            <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm animate-fade-in" delay="150ms">
              <h2 className="mb-3 text-sm font-semibold text-gray-700">Analysis Progress</h2>
              <ProgressBar stages={stages} />
            </div>
          )}

          {/* Error display */}
          {error && <ErrorBanner message={error} />}

          {/* Result cards — each appears as its SSE event arrives */}
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {results.repo_overview && (
              <RepoOverviewCard data={results.repo_overview} />
            )}
            {results.architecture && (
              <ArchitectureCard data={results.architecture} />
            )}
            {results.dependencies && (
              <DependenciesCard data={results.dependencies} />
            )}
            {results.documentation && (
              <DocumentationCard data={results.documentation} />
            )}
            {results.roadmap && (
              <RoadmapCard data={results.roadmap} />
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
