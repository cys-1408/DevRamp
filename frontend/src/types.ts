// ------------------------------------------------------------
// TypeScript types mirroring the backend Pydantic models.
// Keep in sync with backend/models.py
// ------------------------------------------------------------

// ── Request ──────────────────────────────────────────────────
export interface AnalyzeRequest {
  repo_path: string;
}

// ── Repo Overview ─────────────────────────────────────────────
export interface RepoOverviewResult {
  root_path: string;
  total_files: number;
  languages: Record<string, number>;
  extensions: Record<string, number>;
  top_level_dirs: string[];
  manifest_files: string[];
  entry_points: string[];
  doc_files: string[];
  file_tree: string[];
  readme_snippet: string;
}

// ── Architecture ──────────────────────────────────────────────
export interface ModuleInfo {
  name: string;
  path: string;
  responsibility: string;
}

export interface ArchResult {
  app_type: string;
  architecture_pattern: string;
  entry_points: string[];
  modules: ModuleInfo[];
  flow_summary: string;
  tech_stack: string[];
}

// ── Dependencies ─────────────────────────────────────────────
export interface DependencyChain {
  from_module: string;
  to_module: string;
  relationship: string;
}

export interface DepResult {
  external_deps: string[];
  dev_deps: string[];
  internal_relationships: DependencyChain[];
  patterns_detected: string[];
  central_modules: string[];
}

// ── Documentation ─────────────────────────────────────────────
export interface DocResult {
  available_docs: string[];
  strengths: string[];
  gaps: string[];
  setup_instructions_present: boolean;
  api_docs_present: boolean;
  recommendations: string[];
}

// ── Roadmap ───────────────────────────────────────────────────
export interface RoadmapStep {
  order: number;
  title: string;
  description: string;
  files_to_read: string[];
}

export interface RoadmapResult {
  recommended_starting_point: string;
  concepts_to_understand: string[];
  learning_steps: RoadmapStep[];
  first_contribution: string;
  why_first_contribution: string;
}

// ── SSE events ────────────────────────────────────────────────
export type EventType =
  | 'repo_overview'
  | 'architecture'
  | 'dependencies'
  | 'documentation'
  | 'roadmap'
  | 'error';

export interface RepoOverviewEvent {
  type: 'repo_overview';
  status: 'complete';
  data: RepoOverviewResult;
}

export interface ArchitectureEvent {
  type: 'architecture';
  status: 'complete';
  data: ArchResult;
}

export interface DependenciesEvent {
  type: 'dependencies';
  status: 'complete';
  data: DepResult;
}

export interface DocumentationEvent {
  type: 'documentation';
  status: 'complete';
  data: DocResult;
}

export interface RoadmapEvent {
  type: 'roadmap';
  status: 'complete';
  data: RoadmapResult;
}

export interface ErrorEvent {
  type: 'error';
  status: 'error';
  data: { message: string };
}

export type AnalysisEvent =
  | RepoOverviewEvent
  | ArchitectureEvent
  | DependenciesEvent
  | DocumentationEvent
  | RoadmapEvent
  | ErrorEvent;

// ── Stage progress ────────────────────────────────────────────
export type StageStatus = 'waiting' | 'analyzing' | 'complete' | 'error';

export interface AnalysisStage {
  key: EventType;
  label: string;
  status: StageStatus;
}

// ── Collected results ─────────────────────────────────────────
export interface AnalysisResults {
  repo_overview: RepoOverviewResult | null;
  architecture: ArchResult | null;
  dependencies: DepResult | null;
  documentation: DocResult | null;
  roadmap: RoadmapResult | null;
}

export type AnalysisStatus = 'idle' | 'running' | 'complete' | 'error';
