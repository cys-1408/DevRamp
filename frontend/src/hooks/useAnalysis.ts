import { useState, useRef, useCallback } from 'react';
import type {
  AnalysisEvent,
  AnalysisResults,
  AnalysisStage,
  AnalysisStatus,
  StageStatus,
} from '../types';

// ---------------------------------------------------------------------------
// Initial state helpers
// ---------------------------------------------------------------------------

const STAGE_KEYS = [
  'repo_overview',
  'architecture',
  'dependencies',
  'documentation',
  'roadmap',
] as const;

const STAGE_LABELS: Record<typeof STAGE_KEYS[number], string> = {
  repo_overview: 'Repository Overview',
  architecture: 'Architecture',
  dependencies: 'Dependencies',
  documentation: 'Documentation',
  roadmap: 'Onboarding Roadmap',
};

function makeInitialStages(): AnalysisStage[] {
  return STAGE_KEYS.map((key) => ({
    key,
    label: STAGE_LABELS[key],
    status: 'waiting' as StageStatus,
  }));
}

function makeInitialResults(): AnalysisResults {
  return {
    repo_overview: null,
    architecture: null,
    dependencies: null,
    documentation: null,
    roadmap: null,
  };
}

// ---------------------------------------------------------------------------
// SSE line parser
// ---------------------------------------------------------------------------

/**
 * Parse raw SSE text into AnalysisEvent objects.
 *
 * The backend emits:
 *   data: <json>\n\n
 *
 * A single ReadableStream chunk may contain 0, 1, or multiple events,
 * and events may be split across chunks. We therefore maintain a running
 * buffer and extract complete events whenever we see a blank line.
 */
function parseSSEChunk(buffer: string): { events: AnalysisEvent[]; remaining: string } {
  const events: AnalysisEvent[] = [];
  // Split on double newline (SSE event separator).
  const parts = buffer.split('\n\n');
  // The last element is an incomplete event (or empty) — keep it in the buffer.
  const remaining = parts.pop() ?? '';

  for (const part of parts) {
    const lines = part.split('\n');
    for (const line of lines) {
      if (line.startsWith('data:')) {
        const json = line.slice('data:'.length).trim();
        if (!json) continue;
        try {
          const event = JSON.parse(json) as AnalysisEvent;
          events.push(event);
        } catch {
          // Malformed JSON — skip silently (backend guarantees valid JSON).
          console.warn('[useAnalysis] Malformed SSE data:', json);
        }
      }
    }
  }

  return { events, remaining };
}

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

export interface UseAnalysisReturn {
  /** All parsed SSE events received so far. */
  events: AnalysisEvent[];
  /** Structured results keyed by event type. */
  results: AnalysisResults;
  /** Per-stage progress indicators. */
  stages: AnalysisStage[];
  /** Overall pipeline status. */
  status: AnalysisStatus;
  /** Error message if status === 'error'. */
  error: string | null;
  /** Start a new analysis. Resets all previous state. */
  start: (repoPath: string) => Promise<void>;
}

export function useAnalysis(): UseAnalysisReturn {
  const [events, setEvents] = useState<AnalysisEvent[]>([]);
  const [results, setResults] = useState<AnalysisResults>(makeInitialResults());
  const [stages, setStages] = useState<AnalysisStage[]>(makeInitialStages());
  const [status, setStatus] = useState<AnalysisStatus>('idle');
  const [error, setError] = useState<string | null>(null);

  // Abort controller so the user can start a new analysis mid-stream.
  const abortRef = useRef<AbortController | null>(null);

  // Helper: update a single stage's status.
  const updateStage = useCallback(
    (key: string, stageStatus: StageStatus) => {
      setStages((prev) =>
        prev.map((s) => (s.key === key ? { ...s, status: stageStatus } : s)),
      );
    },
    [],
  );

  const start = useCallback(async (repoPath: string) => {
    // Cancel any in-progress stream.
    if (abortRef.current) {
      abortRef.current.abort();
    }
    const controller = new AbortController();
    abortRef.current = controller;

    // Reset all state.
    setEvents([]);
    setResults(makeInitialResults());
    setStages(makeInitialStages());
    setError(null);
    setStatus('running');

    // Mark the first stage as "analyzing" immediately so the UI reacts.
    setStages((prev) =>
      prev.map((s, i) => (i === 0 ? { ...s, status: 'analyzing' } : s)),
    );

    try {
      const response = await fetch('/api/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ repo_path: repoPath }),
        signal: controller.signal,
      });

      if (!response.ok) {
        // HTTP-level error (shouldn't normally happen for the SSE endpoint,
        // but handle it gracefully).
        const text = await response.text().catch(() => `HTTP ${response.status}`);
        throw new Error(text || `HTTP ${response.status}`);
      }

      if (!response.body) {
        throw new Error('No response body — SSE stream unavailable.');
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let sseBuffer = '';

      // Track which stage comes after the current completed one.
      const stageOrder = [...STAGE_KEYS];

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        sseBuffer += decoder.decode(value, { stream: true });
        const { events: parsed, remaining } = parseSSEChunk(sseBuffer);
        sseBuffer = remaining;

        for (const event of parsed) {
          // Add to raw event list.
          setEvents((prev) => [...prev, event]);

          if (event.type === 'error') {
            // Backend sent an error event.
            setError(event.data.message);
            setStatus('error');
            // Mark all pending stages as error.
            setStages((prev) =>
              prev.map((s) =>
                s.status === 'waiting' || s.status === 'analyzing'
                  ? { ...s, status: 'error' }
                  : s,
              ),
            );
            return;
          }

          // Mark the current stage complete.
          updateStage(event.type, 'complete');

          // Update the appropriate results slice.
          if (event.type === 'repo_overview') {
            setResults((prev) => ({ ...prev, repo_overview: event.data }));
          } else if (event.type === 'architecture') {
            setResults((prev) => ({ ...prev, architecture: event.data }));
          } else if (event.type === 'dependencies') {
            setResults((prev) => ({ ...prev, dependencies: event.data }));
          } else if (event.type === 'documentation') {
            setResults((prev) => ({ ...prev, documentation: event.data }));
          } else if (event.type === 'roadmap') {
            setResults((prev) => ({ ...prev, roadmap: event.data }));
          }

          // Mark the next stage as "analyzing" while we wait for it.
          const idx = stageOrder.indexOf(event.type as typeof STAGE_KEYS[number]);
          if (idx >= 0 && idx < stageOrder.length - 1) {
            updateStage(stageOrder[idx + 1], 'analyzing');
          }
        }
      }

      // Stream complete — any remaining buffer should be empty, but flush it.
      if (sseBuffer.trim()) {
        const { events: leftover } = parseSSEChunk(sseBuffer + '\n\n');
        for (const event of leftover) {
          setEvents((prev) => [...prev, event]);
        }
      }

      setStatus('complete');
    } catch (err: unknown) {
      if (err instanceof Error && err.name === 'AbortError') {
        // User started a new analysis — not a real error.
        return;
      }
      const message = err instanceof Error ? err.message : 'Unknown error';
      setError(message);
      setStatus('error');
      setStages((prev) =>
        prev.map((s) =>
          s.status === 'analyzing' || s.status === 'waiting'
            ? { ...s, status: 'error' }
            : s,
        ),
      );
    }
  }, [updateStage]);

  return { events, results, stages, status, error, start };
}
