/**
 * Frontend tests — Phase 4.
 *
 * Tests are divided into:
 * 1. SSE parsing (pure logic, no DOM)
 * 2. RepoInput component
 * 3. ProgressBar component
 * 4. ErrorBanner component
 * 5. useAnalysis hook (with fetch mocked)
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, act } from '@testing-library/react';
import type { AnalysisEvent, AnalysisResults, AnalysisStage } from '../types';

// ---------------------------------------------------------------------------
// Helpers — replicate the SSE parser from the hook without importing it
// (avoids coupling the test to the hook internals)
// ---------------------------------------------------------------------------

function parseSSEChunk(buffer: string): { events: AnalysisEvent[]; remaining: string } {
  const events: AnalysisEvent[] = [];
  const parts = buffer.split('\n\n');
  const remaining = parts.pop() ?? '';
  for (const part of parts) {
    for (const line of part.split('\n')) {
      if (line.startsWith('data:')) {
        const json = line.slice('data:'.length).trim();
        if (!json) continue;
        try {
          events.push(JSON.parse(json) as AnalysisEvent);
        } catch {
          // ignore
        }
      }
    }
  }
  return { events, remaining };
}

// ---------------------------------------------------------------------------
// 1. SSE parsing
// ---------------------------------------------------------------------------

describe('parseSSEChunk', () => {
  it('parses a single complete event', () => {
    const chunk = 'data: {"type":"repo_overview","status":"complete","data":{}}\n\n';
    const { events, remaining } = parseSSEChunk(chunk);
    expect(events).toHaveLength(1);
    expect(events[0].type).toBe('repo_overview');
    expect(remaining).toBe('');
  });

  it('parses multiple events in one chunk', () => {
    const chunk = [
      'data: {"type":"repo_overview","status":"complete","data":{}}\n\n',
      'data: {"type":"architecture","status":"complete","data":{}}\n\n',
    ].join('');
    const { events } = parseSSEChunk(chunk);
    expect(events).toHaveLength(2);
    expect(events[0].type).toBe('repo_overview');
    expect(events[1].type).toBe('architecture');
  });

  it('buffers an incomplete event', () => {
    const chunk = 'data: {"type":"repo_overview","status":"complete","dat';
    const { events, remaining } = parseSSEChunk(chunk);
    expect(events).toHaveLength(0);
    expect(remaining).toBe(chunk);
  });

  it('handles split across two chunks', () => {
    const part1 = 'data: {"type":"repo_overview","status":"complete","data":{}}\n';
    const part2 = '\ndata: {"type":"architecture","status":"complete","data":{}}\n\n';
    const combined = part1 + part2;
    const { events } = parseSSEChunk(combined);
    expect(events).toHaveLength(2);
  });

  it('skips malformed JSON gracefully', () => {
    const chunk = 'data: NOT_JSON\n\ndata: {"type":"roadmap","status":"complete","data":{}}\n\n';
    const { events } = parseSSEChunk(chunk);
    expect(events).toHaveLength(1);
    expect(events[0].type).toBe('roadmap');
  });

  it('parses error event', () => {
    const chunk =
      'data: {"type":"error","status":"error","data":{"message":"Path not found"}}\n\n';
    const { events } = parseSSEChunk(chunk);
    expect(events[0].type).toBe('error');
    expect(events[0].status).toBe('error');
  });

  it('all five event types parse correctly', () => {
    const types = ['repo_overview', 'architecture', 'dependencies', 'documentation', 'roadmap'];
    for (const type of types) {
      const chunk = `data: {"type":"${type}","status":"complete","data":{}}\n\n`;
      const { events } = parseSSEChunk(chunk);
      expect(events[0].type).toBe(type);
    }
  });
});

// ---------------------------------------------------------------------------
// 2. RepoInput component
// ---------------------------------------------------------------------------

import { RepoInput } from '../components/RepoInput';

describe('RepoInput', () => {
  it('renders the input and button', () => {
    render(<RepoInput onStart={vi.fn()} isRunning={false} />);
    expect(screen.getByRole('textbox')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /analyze repository/i })).toBeInTheDocument();
  });

  it('button is disabled when path is empty', () => {
    render(<RepoInput onStart={vi.fn()} isRunning={false} />);
    const button = screen.getByRole('button');
    expect(button).toBeDisabled();
  });

  it('button is enabled when path is entered', () => {
    render(<RepoInput onStart={vi.fn()} isRunning={false} />);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: './sample-repo' } });
    expect(screen.getByRole('button')).not.toBeDisabled();
  });

  it('calls onStart with trimmed path when submitted', () => {
    const onStart = vi.fn();
    render(<RepoInput onStart={onStart} isRunning={false} />);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: '  ./sample-repo  ' } });
    fireEvent.click(screen.getByRole('button'));
    expect(onStart).toHaveBeenCalledWith('./sample-repo');
  });

  it('shows loading state while running', () => {
    render(<RepoInput onStart={vi.fn()} isRunning={true} />);
    expect(screen.getByText(/analyzing/i)).toBeInTheDocument();
  });

  it('button is disabled while running', () => {
    render(<RepoInput onStart={vi.fn()} isRunning={true} />);
    expect(screen.getByRole('button')).toBeDisabled();
  });

  it('input is disabled while running', () => {
    render(<RepoInput onStart={vi.fn()} isRunning={true} />);
    expect(screen.getByRole('textbox')).toBeDisabled();
  });

  it('does not call onStart for empty/whitespace path', () => {
    const onStart = vi.fn();
    render(<RepoInput onStart={onStart} isRunning={false} />);
    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: '   ' } });
    fireEvent.submit(input.closest('form')!);
    expect(onStart).not.toHaveBeenCalled();
  });
});

// ---------------------------------------------------------------------------
// 3. ProgressBar component
// ---------------------------------------------------------------------------

import { ProgressBar } from '../components/ProgressBar';

const makeStages = (statuses: AnalysisStage['status'][]): AnalysisStage[] => {
  const keys = ['repo_overview', 'architecture', 'dependencies', 'documentation', 'roadmap'] as const;
  const labels = ['Repository Overview', 'Architecture', 'Dependencies', 'Documentation', 'Onboarding Roadmap'];
  return keys.map((key, i) => ({ key, label: labels[i], status: statuses[i] }));
};

describe('ProgressBar', () => {
  it('renders all five stages', () => {
    const stages = makeStages(['waiting', 'waiting', 'waiting', 'waiting', 'waiting']);
    render(<ProgressBar stages={stages} />);
    expect(screen.getByText('Repository Overview')).toBeInTheDocument();
    expect(screen.getByText('Architecture')).toBeInTheDocument();
    expect(screen.getByText('Dependencies')).toBeInTheDocument();
    expect(screen.getByText('Documentation')).toBeInTheDocument();
    expect(screen.getByText('Onboarding Roadmap')).toBeInTheDocument();
  });

  it('renders complete icon for complete stages', () => {
    const stages = makeStages(['complete', 'waiting', 'waiting', 'waiting', 'waiting']);
    render(<ProgressBar stages={stages} />);
    // ✓ icon should appear
    expect(screen.getAllByText('✓').length).toBeGreaterThanOrEqual(1);
  });

  it('renders waiting icon for waiting stages', () => {
    const stages = makeStages(['waiting', 'waiting', 'waiting', 'waiting', 'waiting']);
    render(<ProgressBar stages={stages} />);
    expect(screen.getAllByText('○').length).toBe(5);
  });

  it('renders analyzing icon for analyzing stage', () => {
    const stages = makeStages(['complete', 'analyzing', 'waiting', 'waiting', 'waiting']);
    render(<ProgressBar stages={stages} />);
    expect(screen.getByText('⏳')).toBeInTheDocument();
  });

  it('renders error icon for error stage', () => {
    const stages = makeStages(['error', 'waiting', 'waiting', 'waiting', 'waiting']);
    render(<ProgressBar stages={stages} />);
    expect(screen.getByText('✗')).toBeInTheDocument();
  });

  it('progress bar has correct aria attributes', () => {
    const stages = makeStages(['complete', 'complete', 'waiting', 'waiting', 'waiting']);
    render(<ProgressBar stages={stages} />);
    const bar = screen.getByRole('progressbar');
    expect(bar).toHaveAttribute('aria-valuenow', '40');
  });
});

// ---------------------------------------------------------------------------
// 4. ErrorBanner component
// ---------------------------------------------------------------------------

import { ErrorBanner } from '../components/ErrorBanner';

describe('ErrorBanner', () => {
  it('renders the error message', () => {
    render(<ErrorBanner message="Path does not exist" />);
    expect(screen.getByText(/path does not exist/i)).toBeInTheDocument();
  });

  it('has alert role', () => {
    render(<ErrorBanner message="Something went wrong" />);
    expect(screen.getByRole('alert')).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// 5. useAnalysis hook — fetch mocked
// ---------------------------------------------------------------------------

import { renderHook } from '@testing-library/react';
import { useAnalysis } from '../hooks/useAnalysis';

function makeSSEBody(events: object[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  const chunks = events.map(
    (e) => encoder.encode(`data: ${JSON.stringify(e)}\n\n`),
  );
  let idx = 0;
  return new ReadableStream({
    pull(controller) {
      if (idx < chunks.length) {
        controller.enqueue(chunks[idx++]);
      } else {
        controller.close();
      }
    },
  });
}

const MOCK_OVERVIEW = {
  root_path: '/test',
  total_files: 5,
  languages: { TypeScript: 5 },
  extensions: { '.ts': 5 },
  top_level_dirs: ['src'],
  manifest_files: ['package.json'],
  entry_points: ['src/index.ts'],
  doc_files: ['README.md'],
  file_tree: ['src/index.ts'],
  readme_snippet: '# Test',
} satisfies AnalysisResults['repo_overview'];

const MOCK_ARCH = {
  app_type: 'REST API',
  architecture_pattern: 'Controller → Service',
  entry_points: ['src/index.ts'],
  modules: [],
  flow_summary: 'Request → Controller → Service → Response',
  tech_stack: ['TypeScript'],
} satisfies AnalysisResults['architecture'];

function mockFetchOk(events: object[]) {
  const stream = makeSSEBody(events);
  global.fetch = vi.fn().mockResolvedValue({
    ok: true,
    body: stream,
  } as unknown as Response);
}

describe('useAnalysis hook', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('starts with idle status and no results', () => {
    const { result } = renderHook(() => useAnalysis());
    expect(result.current.status).toBe('idle');
    expect(result.current.results.repo_overview).toBeNull();
    expect(result.current.error).toBeNull();
  });

  it('sets status to running when start is called', async () => {
    mockFetchOk([
      { type: 'repo_overview', status: 'complete', data: MOCK_OVERVIEW },
    ]);
    const { result } = renderHook(() => useAnalysis());
    await act(async () => {
      void result.current.start('./sample-repo');
    });
    // After awaiting, status should be complete (stream exhausted)
    expect(['running', 'complete']).toContain(result.current.status);
  });

  it('populates repo_overview result after event arrives', async () => {
    mockFetchOk([
      { type: 'repo_overview', status: 'complete', data: MOCK_OVERVIEW },
    ]);
    const { result } = renderHook(() => useAnalysis());
    await act(async () => {
      await result.current.start('./sample-repo');
    });
    expect(result.current.results.repo_overview).not.toBeNull();
    expect(result.current.results.repo_overview?.total_files).toBe(5);
  });

  it('populates architecture result after event arrives', async () => {
    mockFetchOk([
      { type: 'repo_overview', status: 'complete', data: MOCK_OVERVIEW },
      { type: 'architecture', status: 'complete', data: MOCK_ARCH },
    ]);
    const { result } = renderHook(() => useAnalysis());
    await act(async () => {
      await result.current.start('./sample-repo');
    });
    expect(result.current.results.architecture?.app_type).toBe('REST API');
  });

  it('marks stage as complete when event arrives', async () => {
    mockFetchOk([
      { type: 'repo_overview', status: 'complete', data: MOCK_OVERVIEW },
    ]);
    const { result } = renderHook(() => useAnalysis());
    await act(async () => {
      await result.current.start('./sample-repo');
    });
    const overviewStage = result.current.stages.find((s) => s.key === 'repo_overview');
    expect(overviewStage?.status).toBe('complete');
  });

  it('sets status to complete when stream finishes', async () => {
    const events = [
      { type: 'repo_overview', status: 'complete', data: MOCK_OVERVIEW },
      { type: 'architecture', status: 'complete', data: MOCK_ARCH },
      { type: 'dependencies', status: 'complete', data: { external_deps: [], dev_deps: [], internal_relationships: [], patterns_detected: [], central_modules: [] } },
      { type: 'documentation', status: 'complete', data: { available_docs: [], strengths: [], gaps: [], setup_instructions_present: false, api_docs_present: false, recommendations: [] } },
      { type: 'roadmap', status: 'complete', data: { recommended_starting_point: 'Start here', concepts_to_understand: [], learning_steps: [], first_contribution: 'Write a test', why_first_contribution: 'Safe' } },
    ];
    mockFetchOk(events);
    const { result } = renderHook(() => useAnalysis());
    await act(async () => {
      await result.current.start('./sample-repo');
    });
    expect(result.current.status).toBe('complete');
  });

  it('sets error and status on backend error event', async () => {
    mockFetchOk([
      { type: 'error', status: 'error', data: { message: 'Path does not exist' } },
    ]);
    const { result } = renderHook(() => useAnalysis());
    await act(async () => {
      await result.current.start('/bad/path');
    });
    expect(result.current.status).toBe('error');
    expect(result.current.error).toBe('Path does not exist');
  });

  it('sets error on network failure', async () => {
    global.fetch = vi.fn().mockRejectedValue(new Error('Network error'));
    const { result } = renderHook(() => useAnalysis());
    await act(async () => {
      await result.current.start('./sample-repo');
    });
    expect(result.current.status).toBe('error');
    expect(result.current.error).toContain('Network error');
  });

  it('resets previous results when new analysis starts', async () => {
    // First run
    mockFetchOk([
      { type: 'repo_overview', status: 'complete', data: MOCK_OVERVIEW },
    ]);
    const { result } = renderHook(() => useAnalysis());
    await act(async () => {
      await result.current.start('./sample-repo');
    });
    expect(result.current.results.repo_overview).not.toBeNull();

    // Second run — mock returns error
    mockFetchOk([
      { type: 'error', status: 'error', data: { message: 'oops' } },
    ]);
    await act(async () => {
      await result.current.start('/bad');
    });
    // After reset, repo_overview should be null then set to error state
    // The status should reflect the new run's outcome
    expect(result.current.status).toBe('error');
  });

  it('calls fetch with correct method and headers', async () => {
    mockFetchOk([]);
    const { result } = renderHook(() => useAnalysis());
    await act(async () => {
      await result.current.start('./my-repo');
    });
    expect(global.fetch).toHaveBeenCalledWith(
      '/api/analyze',
      expect.objectContaining({
        method: 'POST',
        headers: expect.objectContaining({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ repo_path: './my-repo' }),
      }),
    );
  });
});
