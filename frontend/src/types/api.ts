export interface ToolSettings {
  default_page_size: string;
  default_margins_json: Record<string, number>;
}

export interface ProtectedZone {
  label: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface SafeAreaConfig {
  top: number;
  bottom: number;
  left: number;
  right: number;
  header_height: number;
  footer_height: number;
  protected_zones: ProtectedZone[];
}

export interface LetterheadTemplate {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  original_filename: string;
  original_mime_type: string;
  page_width: number;
  page_height: number;
  page_size_name: string;
  orientation: "portrait" | "landscape";
  safe_area_json: SafeAreaConfig;
  is_default: boolean;
  preview_url: string | null;
  pdf_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentItem {
  id: string;
  user_id: string;
  template_id: string | null;
  continuation_template_id: string | null;
  original_filename: string;
  file_type: "pdf" | "docx" | "txt";
  mime_type: string;
  file_size_bytes: number;
  page_count: number;
  detected_width: number | null;
  detected_height: number | null;
  detected_orientation: string | null;
  processing_mode: "pdf_overlay" | "smart_reflow";
  created_at: string;
}

export type PageSizeChoice =
  | "match_template"
  | "keep_content"
  | "A4"
  | "A3"
  | "A5"
  | "Letter"
  | "Legal"
  | "custom";

export type OrientationChoice = "auto" | "portrait" | "landscape";
export type PlacementModeChoice = "fit_safe_area" | "contain_page" | "custom";

export interface PageOverrideSetting {
  offset_x?: number;
  offset_y?: number;
  content_scale?: number;
  margin_top?: number;
  margin_bottom?: number;
  margin_left?: number;
  margin_right?: number;
  template_id?: string | null;
}

export interface ProcessingSettings {
  id: string;
  job_id: string;
  first_template_id: string | null;
  continuation_template_id: string | null;
  use_continuation_template: boolean;
  page_size: PageSizeChoice;
  custom_width: number | null;
  custom_height: number | null;
  orientation: OrientationChoice;
  placement_mode: PlacementModeChoice;
  offset_x: number;
  offset_y: number;
  content_scale: number;
  margin_top: number;
  margin_bottom: number;
  margin_left: number;
  margin_right: number;
  background_opacity: number;
  preserve_aspect_ratio: boolean;
  page_numbering_enabled: boolean;
  page_numbering_format: string;
  page_overrides_json: Record<string, PageOverrideSetting>;
  updated_at: string;
}

export interface ValidationIssue {
  code: string;
  severity: "error" | "warning" | "info";
  page_number: number | null;
  message: string;
  suggestion?: string | null;
  bbox?: number[] | null;
}

export interface PageMetric {
  page_number: number;
  width: number;
  height: number;
  orientation: string;
  text_block_count: number;
  image_count: number;
  drawing_count: number;
  is_blank: boolean;
  has_unembedded_fonts: boolean;
  min_font_size: number | null;
  effective_scale: number;
}

export interface ValidationReport {
  id: string;
  job_id: string;
  is_valid: boolean;
  overall_severity: "valid" | "warning" | "error";
  error_count: number;
  warning_count: number;
  summary: string;
  issues_json: ValidationIssue[];
  page_metrics_json: PageMetric[];
  created_at: string;
}

export interface ProcessingJob {
  id: string;
  user_id: string;
  document_id: string;
  processing_mode: "pdf_overlay" | "smart_reflow";
  status: string;
  progress_pct: number;
  page_count: number;
  error_message: string | null;
  processing_ms: number | null;
  preview_url: string | null;
  download_url: string | null;
  source_download_url: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  document: DocumentItem | null;
  settings: ProcessingSettings | null;
  validation_report: ValidationReport | null;
}

export interface DashboardStats {
  total_documents_processed: number;
  saved_templates_count: number;
  completed_jobs_count: number;
  attention_jobs_count: number;
  failed_jobs_count: number;
  recent_jobs: ProcessingJob[];
  recent_templates: LetterheadTemplate[];
}

export interface LayoutSuggestion {
  id: string;
  title: string;
  reason: string;
  recommended_patch: Partial<ProcessingSettings>;
}

export interface DemoWorkspaceResponse {
  template: LetterheadTemplate;
  jobs: ProcessingJob[];
}

export interface SystemHealth {
  status: string;
  app_name: string;
  database_connected: boolean;
  database_dialect: string;
  libreoffice_available: boolean;
  celery_mode: string;
  clamav_enabled: boolean;
}
