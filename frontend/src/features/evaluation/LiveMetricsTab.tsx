import React, { useState, useEffect } from "react";
import {
  RefreshCw,
} from "lucide-react";
import { StatList } from "../../components/ui/StatList";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import { EvalLiveMetrics } from "./types";
import { getAccessToken, authFetch } from "../../api/client";

export const LiveMetricsTab: React.FC = () => {
  const [metrics, setMetrics] = useState<EvalLiveMetrics | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    fetchLiveMetrics();
  }, []);

  const fetchLiveMetrics = async () => {
    setIsLoading(true);
    try {
      const token = getAccessToken();
      const res = await authFetch("/api/v1/eval/live", {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (res.ok) {
        const data = await res.json();
        setMetrics(data);
      }
    } catch {
      // Handle error
    } finally {
      setIsLoading(false);
    }
  };

  if (isLoading || !metrics) {
    return (
      <div className="py-24 text-center text-zinc-500">
        Loading your chat activity…
      </div>
    );
  }

  const satisfactionRatio = metrics.satisfaction_gauge.ratio;
  const costs = metrics.tokens_and_cost.map((d) => d.cost_usd);
  const totalCost = costs.some((c) => c === null)
    ? null
    : costs.reduce<number>((acc, c) => acc + (c ?? 0), 0);

  const totalQuestions = metrics.questions_per_day.reduce((acc, cur) => acc + cur.count, 0);
  // The API reports 0 ms for a day with no questions; that is missing data, not an instant answer.
  const latency = metrics.latency_p50_p95.map((d) => ({
    ...d,
    p50: d.p50 || null,
    p95: d.p95 || null,
  }));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between pb-3 border-b border-zinc-200">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 flex items-center gap-2 text-balance">
            Your chats in the last 7 days
          </h2>
          <p className="text-xs text-zinc-500 text-pretty">
            How many questions you asked, how fast answers came, what they cost, and how you rated
            them.
          </p>
        </div>

        <button
          onClick={fetchLiveMetrics}
          className="flex items-center gap-1.5 px-3 py-1.5 bg-white hover:bg-zinc-50 border border-zinc-200 rounded-lg text-xs font-medium text-zinc-700 transition-colors cursor-pointer shadow-xs"
        >
          <RefreshCw className="size-3.5" />
          Refresh
        </button>
      </div>

      <StatList
        stats={[
          {
            label: "Your ratings",
            value: satisfactionRatio === null ? "—" : `${(satisfactionRatio * 100).toFixed(1)}%`,
            note:
              satisfactionRatio === null
                ? "No answers rated yet"
                : `Positive: ${metrics.satisfaction_gauge.positive_ratings} helpful, ${metrics.satisfaction_gauge.negative_ratings} not helpful`,
          },
          {
            label: "Questions asked",
            value: totalQuestions,
            note: `About ${Math.round(totalQuestions / 7)} a day`,
          },
          {
            label: "AI tokens used",
            value: metrics.tokens_and_cost.reduce((acc, cur) => acc + cur.tokens, 0).toLocaleString(),
            note: "A token is about three quarters of a word",
          },
          {
            label: "Cost",
            value: totalCost === null ? "—" : `$${totalCost.toFixed(4)}`,
            note:
              totalCost === null
                ? "Unknown: the model has no entry in the pricing table"
                : "From your answers' token usage",
          },
        ]}
      />

      {/* Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Questions Per Day Area Chart */}
        <div className="bg-white border border-zinc-200 rounded-xl p-5 space-y-4 shadow-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-zinc-900">
              Questions per day
            </h3>
            <span className="text-[11px] text-zinc-500">Past 7 days</span>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={metrics.questions_per_day}
                margin={{ top: 10, right: 10, left: -20, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e4e4e7" />
                <XAxis dataKey="date" stroke="#71717a" fontSize={11} />
                <YAxis stroke="#71717a" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#ffffff",
                    borderColor: "#e4e4e7",
                    color: "#18181b",
                    fontSize: "12px",
                    boxShadow: "0 1px 3px rgba(0,0,0,0.1)",
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="count"
                  name="Questions"
                  stroke="#047857"
                  fill="#047857"
                  fillOpacity={0.15}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Latency Percentiles (p50 / p95) Line Chart */}
        <div className="bg-white border border-zinc-200 rounded-xl p-5 space-y-4 shadow-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-zinc-900">
              How long answers took (ms)
            </h3>
            <span className="text-[11px] text-zinc-500">
              p50 vs p95 response time
            </span>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={latency}
                margin={{ top: 10, right: 10, left: -10, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e4e4e7" />
                <XAxis dataKey="date" stroke="#71717a" fontSize={11} />
                <YAxis stroke="#71717a" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#ffffff",
                    borderColor: "#e4e4e7",
                    color: "#18181b",
                    fontSize: "12px",
                    boxShadow: "0 1px 3px rgba(0,0,0,0.1)",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Line
                  type="monotone"
                  dataKey="p50"
                  connectNulls
                  name="Usual time"
                  stroke="#047857"
                  strokeWidth={2}
                />
                <Line
                  type="monotone"
                  dataKey="p95"
                  connectNulls
                  name="Slowest 5%"
                  stroke="#d97706"
                  strokeWidth={2}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Confidence Score Distribution Histogram (10 bins) */}
        <div className="bg-white border border-zinc-200 rounded-xl p-5 space-y-4 lg:col-span-2 shadow-xs">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-zinc-900 text-balance">
                How sure RepoGPT was
              </h3>
              <p className="text-xs text-zinc-500 text-pretty">
                Number of answers at each confidence level.
              </p>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={metrics.confidence_distribution}
                margin={{ top: 10, right: 10, left: -20, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e4e4e7" />
                <XAxis dataKey="range" stroke="#71717a" fontSize={11} />
                <YAxis stroke="#71717a" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#ffffff",
                    borderColor: "#e4e4e7",
                    color: "#18181b",
                    fontSize: "12px",
                    boxShadow: "0 1px 3px rgba(0,0,0,0.1)",
                  }}
                />
                <Bar
                  dataKey="count"
                  name="Answers"
                  fill="#047857"
                  radius={[4, 4, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};
