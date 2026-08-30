import { useState } from 'react';
import { cn } from '../lib/utils';

interface RepoInputProps {
  onStart: (repoPath: string) => void;
  isRunning: boolean;
}

export function RepoInput({ onStart, isRunning }: RepoInputProps) {
  const [path, setPath] = useState('');

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = path.trim();
    if (!trimmed || isRunning) return;
    onStart(trimmed);
  };

  return (
    <form onSubmit={handleSubmit} className="w-full max-w-2xl">
      <label
        htmlFor="repo-path"
        className="block text-sm font-medium text-gray-700 mb-1"
      >
        Repository Path
      </label>
      <div className="flex gap-2">
        <input
          id="repo-path"
          type="text"
          value={path}
          onChange={(e) => setPath(e.target.value)}
          placeholder="e.g. ./sample-repo or C:\path\to\project"
          disabled={isRunning}
          className={cn(
            'flex-1 rounded-md border border-gray-300 px-3 py-2 text-sm',
            'focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent',
            'disabled:bg-gray-100 disabled:cursor-not-allowed',
          )}
        />
        <button
          type="submit"
          disabled={!path.trim() || isRunning}
          className={cn(
            'rounded-md px-4 py-2 text-sm font-medium text-white',
            'bg-blue-600 hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500',
            'disabled:bg-gray-400 disabled:cursor-not-allowed',
            'transition-colors duration-150',
          )}
        >
          {isRunning ? (
            <span className="flex items-center gap-2">
              <span
                className="inline-block h-3 w-3 rounded-full border-2 border-white border-t-transparent animate-spin"
                aria-hidden="true"
              />
              Analyzing…
            </span>
          ) : (
            'Analyze Repository'
          )}
        </button>
      </div>
    </form>
  );
}
