import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import {
  AlertCircle,
  Loader2,
  ArrowRight,
  StopCircle,
  X,
  FileCode,
  ShieldCheck,
  Filter,
  Database,
} from "lucide-react";
import { toast } from "sonner";
import { streamSSE } from "../../api/sse";
import { authFetch, readApiError } from "../../api/client";
import { DialogOverlay } from "../../components/ui/DialogOverlay";

interface IngestionStepperProps {
  jobId: string;
  repoId: string;
  isOpen: boolean;
  onClose: () => void;
}

const STEPS = [
  { label: "Downloading the code", icon: FileCode, stages: ["queued", "fetching"] },
  { label: "Unpacking files safely", icon: ShieldCheck, stages: ["extracting"] },
  { label: "Reading the code", icon: Filter, stages: ["filtering", "parsing", "redacting", "chunking"] },
  { label: "Making it searchable", icon: Database, stages: ["embedding", "indexing", "graph", "overview"] },
];

const FINISHED = ["succeeded", "failed", "cancelled"];

type StepState = "completed" | "active" | "stopped" | "pending";

/** How to draw one step, from the stage and status that the server reported last. */
export function stepState(index: number, stage: string, status: string): StepState {
  if (status === "succeeded") return "completed";
  const current = STEPS.findIndex((step) => step.stages.includes(stage));
  if (index < current) return "completed";
  if (index > current) return "pending";
  return FINISHED.includes(status) ? "stopped" : "active";
}

interface JobProgressEvent {
  stage: string;
  progress: number;
  message: string;
  counters?: {
    files_scanned?: number;
    files_kept?: number;
    files_skipped?: number;
    loc?: number;
  };
  warnings?: string[];
  status: string;
}

export const IngestionStepper: React.FC<IngestionStepperProps> = ({
  jobId,
  repoId,
  isOpen,
  onClose,
}) => {
  const navigate = useNavigate();
  const [currentStage, setCurrentStage] = useState<string>("queued");
  const [progressPercent, setProgressPercent] = useState<number>(0);
  const [statusMessage, setStatusMessage] = useState<string>("Waiting for a free worker…");
  const [counters, setCounters] = useState<JobProgressEvent["counters"]>({});
  const [warnings, setWarnings] = useState<string[]>([]);
  const [jobStatus, setJobStatus] = useState<string>("queued");
  const [isCancelling, setIsCancelling] = useState<boolean>(false);

  useEffect(() => {
    if (!isOpen || !jobId) return;

    const controller = new AbortController();
    let polling: number | undefined;
    let finished = false;

    const show = (payload: JobProgressEvent) => {
      setCurrentStage(payload.stage);
      setProgressPercent(payload.progress || 0);
      if (payload.message) setStatusMessage(payload.message);
      if (payload.counters && Object.keys(payload.counters).length > 0) setCounters(payload.counters);
      if (payload.warnings?.length) {
        setWarnings((prev) => Array.from(new Set([...prev, ...payload.warnings!])));
      }
      setJobStatus(payload.status);
      finished = FINISHED.includes(payload.status);
      if (finished) window.clearInterval(polling);
    };

    // The live connection can break (proxy, sleep, server restart): ask every few seconds instead.
    const poll = () => {
      if (finished || controller.signal.aborted || polling !== undefined) return;
      polling = window.setInterval(async () => {
        const res = await authFetch(`/api/v1/jobs/${jobId}`, { signal: controller.signal }).catch(() => null);
        if (res?.ok) show(await res.json());
      }, 3000);
    };

    streamSSE({
      url: `/api/v1/jobs/${jobId}/events`,
      signal: controller.signal,
      onEvent: (event) => {
        if (event.event === "progress" && event.data) show(event.data as JobProgressEvent);
      },
      onDone: poll,
      onError: poll,
    });

    return () => {
      controller.abort();
      window.clearInterval(polling);
    };
  }, [isOpen, jobId]);

  if (!isOpen) return null;

  const handleCancel = async () => {
    setIsCancelling(true);
    try {
      const res = await authFetch(`/api/v1/jobs/${jobId}/cancel`, { method: "POST" });
      if (!res.ok) throw new Error(await readApiError(res, "Could not cancel the import."));
      // Stays "Cancelling…" until the worker has stopped at the next step.
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not cancel the import.");
      setIsCancelling(false);
    }
  };

  const handleGoToRepo = () => {
    onClose();
    navigate(`/app/repos/${repoId}/overview`);
  };

  return (
    <DialogOverlay label="Import progress" onClose={onClose} className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 p-4">
      <div className="relative w-full max-w-xl bg-white border border-zinc-200 rounded-xl shadow-overlay p-6 text-zinc-900 space-y-6">
        <button
          onClick={onClose}
          aria-label="Close import progress"
          className="p-1.5 rounded-lg text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100 absolute right-4 top-4 transition-colors cursor-pointer"
        >
          <X className="size-5" />
        </button>

        <div>
          <h2 className="text-xl font-bold text-zinc-950 text-balance">Repository import progress</h2>
          <p className="text-xs text-zinc-500 mt-1 font-mono tabular-nums">Job ID: {jobId}</p>
        </div>

        {/* Stepper Steps */}
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {STEPS.map((step, index) => {
            const state = stepState(index, currentStage, jobStatus);
            const Icon = step.icon;
            return (
              <div
                key={step.label}
                className={`p-3 rounded-lg border text-center transition-colors ${
                  state === "active"
                    ? "bg-emerald-50 border-emerald-500 text-emerald-950 font-medium shadow-xs"
                    : state === "completed"
                    ? "bg-green-50 border-green-200 text-green-800"
                    : state === "stopped"
                    ? "bg-red-50 border-red-200 text-red-700"
                    : "bg-zinc-50 border-zinc-200 text-zinc-500"
                }`}
              >
                <div className="flex justify-center mb-1">
                  {state === "active" ? (
                    <Loader2 className="size-5 animate-spin text-emerald-700" />
                  ) : (
                    <Icon className="size-5" />
                  )}
                </div>
                <span className="text-[11px] font-medium block leading-tight">{step.label}</span>
              </div>
            );
          })}
        </div>

        {/* Progress Bar */}
        <div className="space-y-2">
          <div className="flex justify-between text-xs">
            <span role="status" className="text-zinc-600">{statusMessage}</span>
            <span className="font-mono font-semibold text-zinc-900 tabular-nums">{progressPercent}%</span>
          </div>
          <div
            role="progressbar"
            aria-label="Import progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={progressPercent}
            className="halftone-track w-full h-2.5 overflow-hidden"
          >
            <div
              className={`halftone-fill transition-[width] duration-500 ${
                jobStatus === "failed" || jobStatus === "cancelled" ? "text-red-600" : jobStatus === "succeeded" ? "text-green-700" : "text-zinc-950"
              }`}
              style={{ width: `${progressPercent}%` }}
            />
          </div>
        </div>

        {/* Metrics Counters */}
        {counters && Object.keys(counters).length > 0 && (
          <div className="grid grid-cols-4 gap-3 p-3 bg-zinc-50 rounded-xl border border-zinc-200 text-center">
            <div>
              <span className="text-[11px] text-zinc-500 block">Files found</span>
              <span className="text-sm font-mono font-semibold text-zinc-900 tabular-nums">
                {counters.files_scanned ?? 0}
              </span>
            </div>
            <div>
              <span className="text-[11px] text-zinc-500 block">Files read</span>
              <span className="text-sm font-mono font-semibold text-emerald-700 tabular-nums">
                {counters.files_kept ?? 0}
              </span>
            </div>
            <div>
              <span className="text-[11px] text-zinc-500 block" title="Images, build output and very large files are skipped">Files skipped</span>
              <span className="text-sm font-mono font-semibold text-amber-700 tabular-nums">
                {counters.files_skipped ?? 0}
              </span>
            </div>
            <div>
              <span className="text-[11px] text-zinc-500 block">Lines of code</span>
              <span className="text-sm font-mono font-semibold text-zinc-900 tabular-nums">
                {counters.loc ? counters.loc.toLocaleString() : 0}
              </span>
            </div>
          </div>
        )}

        {/* Warnings */}
        {warnings.length > 0 && (
          <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-amber-800 text-xs space-y-1">
            <div className="flex items-center gap-1.5 font-semibold">
              <AlertCircle className="size-4 text-amber-700" />
              <span>Notes</span>
            </div>
            {warnings.map((w, idx) => (
              <p key={idx} className="text-amber-800 pl-5 text-pretty">
                • {w}
              </p>
            ))}
          </div>
        )}

        {/* Footer Actions */}
        <div className="flex items-center justify-between pt-2">
          {!FINISHED.includes(jobStatus) && (
            <button
              onClick={handleCancel}
              disabled={isCancelling}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs text-red-700 hover:text-red-700 border border-red-200 hover:bg-red-50 rounded-lg transition-colors cursor-pointer"
            >
              <StopCircle className="size-4" />
              {isCancelling ? "Cancelling..." : "Cancel import"}
            </button>
          )}

          <div className="ml-auto flex items-center gap-3">
            {jobStatus === "succeeded" ? (
              <button
                onClick={handleGoToRepo}
                className="inline-flex items-center gap-2 px-4 py-2 bg-emerald-700 hover:bg-emerald-800 text-white text-sm font-medium rounded-lg transition-colors shadow-xs cursor-pointer"
              >
                Explore repository
                <ArrowRight className="size-4" />
              </button>
            ) : (
              <button
                onClick={onClose}
                className="px-4 py-2 bg-zinc-100 hover:bg-zinc-200 text-zinc-700 text-sm font-medium rounded-lg transition-colors cursor-pointer"
              >
                {FINISHED.includes(jobStatus) ? "Close" : "Run in background"}
              </button>
            )}
          </div>
        </div>
      </div>
    </DialogOverlay>
  );
};
