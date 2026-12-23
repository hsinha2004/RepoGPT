import type { ReviewDoc } from "./types";

export const reviewTitle = ({ source }: ReviewDoc) =>
  source.type === "upload" ? source.patch_filename || "Patch file" : `Pull request #${source.pr_number || ""}`;

export const severityBadge = (severity: string) => {
  switch (severity) {
    case "critical":
      return "bg-red-700 text-white border-red-700";
    case "high":
      return "bg-amber-50 text-amber-700 border-amber-200";
    case "medium":
      return "bg-yellow-50 text-yellow-800 border-yellow-200";
    case "low":
      return "bg-zinc-100 text-zinc-700 border-zinc-200";
    default:
      return "bg-zinc-100 text-zinc-600 border-zinc-200";
  }
};

export const statusBadge = (status: string) => {
  switch (status) {
    case "accepted":
      return "bg-green-50 text-green-800 border-green-200";
    case "rejected":
      return "bg-zinc-100 text-zinc-500 line-through border-zinc-200";
    case "edited":
      return "bg-green-50 text-green-800 border-green-200";
    case "failed":
      return "bg-red-50 text-red-700 border-red-200";
    case "completed":
      return "bg-zinc-100 text-zinc-600 border-zinc-200";
    default:
      return "bg-amber-50 text-amber-700 border-amber-200";
  }
};
