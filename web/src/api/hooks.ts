import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { get, query, send } from "./client";
import type {
  AgentRow,
  BlockedMerchant,
  CardholderView,
  Decision,
  DecisionDetail,
  Health,
  Home,
  ModelInfo,
  Overview,
  Page,
  Persona,
  Queue,
  Rules,
} from "./types";

export const keys = {
  personas: ["personas"],
  health: ["health"],
  home: (id: string) => ["home", id],
  activity: (id: string, outcome: string) => ["activity", id, outcome],
  overview: (minutes: number) => ["ops", "overview", minutes],
  decisions: (filters: object) => ["ops", "decisions", filters],
  decision: (id: number) => ["ops", "decision", id],
  queue: ["ops", "queue"],
  agents: ["ops", "agents"],
  model: ["ops", "model"],
  blocked: ["ops", "blocked"],
};

export const usePersonas = () => useQuery({ queryKey: keys.personas, queryFn: () => get<Persona[]>("/api/personas") });
export const useHealth = () =>
  useQuery({ queryKey: keys.health, queryFn: () => get<Health>("/api/health"), refetchInterval: 15_000 });

// ---- cardholder ----
export const useHome = (id: string) =>
  useQuery({
    queryKey: keys.home(id),
    queryFn: () => get<Home>(`/api/cardholder/${id}/home`),
    refetchInterval: 5_000, // pending approvals and explanations arrive in the background
  });

export const useActivity = (id: string, outcome: string, beforeId: number | null) =>
  useQuery({
    queryKey: [...keys.activity(id, outcome), beforeId],
    queryFn: () => get<Page<Decision>>(`/api/cardholder/${id}/activity${query({ outcome, before_id: beforeId, limit: 20 })}`),
  });

export function useApprove(cardholderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, approve }: { id: number; approve: boolean }) =>
      send<Decision>("POST", `/api/cardholder/${cardholderId}/approvals/${id}`, { approve }),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.home(cardholderId) }),
  });
}

export function useSaveRules(cardholderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (rules: Rules) => send<CardholderView>("PUT", `/api/cardholder/${cardholderId}/rules`, rules),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.home(cardholderId) }),
  });
}

export function useToggleAgent(cardholderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ agentId, paused }: { agentId: string; paused: boolean }) =>
      send<CardholderView>("POST", `/api/cardholder/${cardholderId}/agents/${agentId}`, { paused }),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.home(cardholderId) }),
  });
}

// ---- ops ----
export const useOverview = (minutes: number) =>
  useQuery({
    queryKey: keys.overview(minutes),
    queryFn: () => get<Overview>(`/api/ops/overview${query({ minutes })}`),
    refetchInterval: 10_000,
  });

export interface DecisionFilters {
  outcome: string;
  category: string;
  cardholder_id: string;
  q: string;
}

export const useDecisions = (filters: DecisionFilters) =>
  useQuery({
    queryKey: keys.decisions(filters),
    queryFn: () => get<Page<Decision>>(`/api/ops/decisions${query({ ...filters, limit: 100 })}`),
  });

export const useDecision = (id: number | null) =>
  useQuery({
    queryKey: keys.decision(id ?? 0),
    queryFn: () => get<DecisionDetail>(`/api/ops/decisions/${id}`),
    enabled: id !== null,
    refetchInterval: (q) => (q.state.data && !q.state.data.explanation && q.state.data.outcome !== "APPROVE" ? 3_000 : false),
  });

export const useQueue = () =>
  useQuery({ queryKey: keys.queue, queryFn: () => get<Queue>("/api/ops/queue"), refetchInterval: 5_000 });

export const useAgents = () => useQuery({ queryKey: keys.agents, queryFn: () => get<AgentRow[]>("/api/ops/agents") });
export const useModel = () => useQuery({ queryKey: keys.model, queryFn: () => get<ModelInfo>("/api/ops/model") });
export const useBlocked = () =>
  useQuery({ queryKey: keys.blocked, queryFn: () => get<BlockedMerchant[]>("/api/ops/merchants/blocked") });

export function useReview() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, note }: { id: number; note: string }) =>
      send<Decision>("POST", `/api/ops/decisions/${id}/review`, { note }),
    onSuccess: (_, v) => {
      qc.invalidateQueries({ queryKey: keys.queue });
      qc.invalidateQueries({ queryKey: keys.decision(v.id) });
    },
  });
}

export function useBlockMerchant() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ merchantId, merchantName, block }: { merchantId: string; merchantName: string; block: boolean }) =>
      block
        ? send("POST", `/api/ops/merchants/${merchantId}/block`, {
            merchant_name: merchantName,
            reason: "after analyst review",
          })
        : send("DELETE", `/api/ops/merchants/${merchantId}/block`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ops"] }),
  });
}

export function useToggleAgentGlobal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ agentId, paused }: { agentId: string; paused: boolean }) =>
      send<AgentRow[]>("POST", `/api/ops/agents/${agentId}`, { paused }),
    onSuccess: (data) => qc.setQueryData(keys.agents, data),
  });
}
