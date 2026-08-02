export type DefectSeverity = "critical" | "major" | "minor";

export interface BoundingBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface DefectDetection {
  defect_type: string;
  severity: DefectSeverity;
  confidence: number;
  description?: string;
  bbox: BoundingBox;
}

export interface InspectionSession {
  id: number;
  uuid: string;
  status: "pending" | "processing" | "completed" | "failed";
  original_image_url: string;
  annotated_image_url?: string;
  image_width?: number;
  image_height?: number;
  total_defects: number;
  critical_count: number;
  major_count: number;
  minor_count: number;
  defects: DefectDetection[];
  processing_time_ms?: number;
  model_version?: string;
  created_at: string;
}
