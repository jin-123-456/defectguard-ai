export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export const SEVERITY_COLORS: Record<string, string> = {
  critical: "red",
  major: "orange",
  minor: "blue",
};

export const SEVERITY_LABELS: Record<string, string> = {
  critical: "Critical",
  major: "Major",
  minor: "Minor",
};

export const DEFECT_TYPES = [
  "scratch",
  "crack",
  "dent",
  "discoloration",
  "missing_component",
  "misalignment",
  "burr",
  "contamination",
  "deformation",
  "corrosion",
] as const;
