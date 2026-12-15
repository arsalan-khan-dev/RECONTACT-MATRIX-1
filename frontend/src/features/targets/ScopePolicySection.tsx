import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Ban, CheckCircle, Pencil, Plus, ShieldAlert, XCircle } from "lucide-react";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { ConfirmModal } from "../../components/ui/ConfirmModal";
import { Input } from "../../components/ui/FormField";
import { EmptyState, ErrorState, SkeletonBlock } from "../../components/ui/States";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import { policyAuthStatusTone, policyStatusTone } from "../../lib/statusBadges";
import type { ScopePolicyCreatePayload, ScopePolicyRead, TargetStatus } from "../../types/governance";
import { useAuth } from "../auth/AuthContext";
import { ScopePolicyFormModal } from "./ScopePolicyFormModal";

interface ScopePolicySectionProps {
  targetId: string;
  targetStatus: TargetStatus;
  defaultLabHost: string;
  policies: ScopePolicyRead[];
  isLoading: boolean;
  error: string | null;
  onRetry: () => void;
}

export function ScopePolicySection({
  targetId,
  targetStatus,
  defaultLabHost,
  policies,
  isLoading,
  error,
  onRetry,
}: ScopePolicySectionProps) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const isAdmin = user?.role === "admin";
  const canMutate = user?.role === "admin" || user?.role === "analyst";

  const [modalOpen, setModalOpen] = useState(false);
  const [editingPolicy, setEditingPolicy] = useState<ScopePolicyRead | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [revokingPolicy, setRevokingPolicy] = useState<ScopePolicyRead | null>(null);
  const [revokeReason, setRevokeReason] = useState("");
  const [reviewingPolicy, setReviewingPolicy] = useState<{
    policy: ScopePolicyRead;
    decision: "approve" | "reject";
    activate: boolean;
  } | null>(null);
  const [reviewNote, setReviewNote] = useState("");

  const invalidateAll = () => {
    queryClient.invalidateQueries({ queryKey: ["target", targetId] });
    queryClient.invalidateQueries({ queryKey: ["scope-policies", targetId] });
  };

  const createMutation = useMutation({
    mutationFn: (payload: ScopePolicyCreatePayload) =>
      apiClient.createScopePolicy(targetId, payload),
    onSuccess: invalidateAll,
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: ScopePolicyCreatePayload }) =>
      apiClient.updateScopePolicy(id, payload),
    onSuccess: invalidateAll,
  });

  const reviewMutation = useMutation({
    mutationFn: ({
      id,
      decision,
      activate,
      reviewNote,
    }: {
      id: string;
      decision: "approve" | "reject";
      activate: boolean;
      reviewNote: string;
    }) => apiClient.reviewScopePolicy(id, {
      decision,
      activate,
      review_note: reviewNote,
      expected_updated_at: reviewingPolicy?.policy.updated_at,
    }),
    onSuccess: () => {
      setActionError(null);
      setReviewingPolicy(null);
      setReviewNote("");
      invalidateAll();
    },
    onError: (err) => {
      setReviewingPolicy(null);
      setReviewNote("");
      setActionError(err instanceof ApiClientError ? err.message : "Review action failed.");
    },
  });

  const revokeMutation = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      apiClient.revokeScopePolicy(id, reason),
    onSuccess: () => {
      setActionError(null);
      setRevokingPolicy(null);
      setRevokeReason("");
      invalidateAll();
    },
    onError: (err) => {
      setRevokingPolicy(null);
      setActionError(err instanceof ApiClientError ? err.message : "Revocation failed.");
    },
  });

  const disableMutation = useMutation({
    mutationFn: (id: string) => apiClient.disableScopePolicy(id),
    onSuccess: () => {
      setActionError(null);
      invalidateAll();
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Disable failed.");
    },
  });

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Scope Policies (Versioned, Deny-by-Default)</CardTitle>
          <p className="mt-0.5 text-xs text-text-secondary">
            Approved, revoked, or expired versions are immutable—create a new version to renew or
            modify boundaries.
          </p>
        </div>
        {canMutate && targetStatus !== "archived" && (
          <Button
            size="sm"
            onClick={() => {
              setEditingPolicy(null);
              setModalOpen(true);
            }}
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            New Policy Draft
          </Button>
        )}
      </CardHeader>

      <CardContent className="space-y-4">
        {actionError && <ErrorState title="Scope Policy Error" message={actionError} />}
        {error && <ErrorState message={error} onRetry={onRetry} />}

        {isLoading ? (
          <div className="space-y-3">
            <SkeletonBlock className="h-20 w-full" />
            <SkeletonBlock className="h-20 w-full" />
          </div>
        ) : policies.length === 0 ? (
          <EmptyState
            title="No scope policies defined"
            description="Scope governance fails closed until a policy draft is created and approved by an administrator."
          />
        ) : (
          <div className="space-y-3">
            {policies.map((policy) => {
              const isEditableDraft =
                policy.policy_status === "draft" &&
                policy.authorization_status === "pending_review";
              const isRevoked = policy.authorization_status === "revoked";

              return (
                <div
                  key={policy.id}
                  className="rounded-lg border border-border bg-surface/70 p-4 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-sm font-semibold text-text-primary">
                        v{policy.version}
                      </span>
                      <Badge tone={policyAuthStatusTone(policy.authorization_status)}>
                        Auth: {policy.authorization_status}
                      </Badge>
                      <Badge tone={policyStatusTone(policy.policy_status)}>
                        Policy: {policy.policy_status}
                      </Badge>
                      <span className="font-mono text-xs text-text-muted">
                        Expires: {new Date(policy.expires_at).toLocaleString()}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      {canMutate && isEditableDraft && (
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => {
                            setEditingPolicy(policy);
                            setModalOpen(true);
                          }}
                        >
                          <Pencil className="h-3 w-3" />
                          Edit Draft
                        </Button>
                      )}

                      {isAdmin && isEditableDraft && policy.created_by !== user?.id && (
                        <>
                          <Button
                            size="sm"
                            onClick={() =>
                              {
                                setReviewNote("");
                                setReviewingPolicy({ policy, decision: "approve", activate: true });
                              }
                            }
                          >
                            <CheckCircle className="h-3 w-3" />
                            Approve &amp; Activate
                          </Button>
                          <Button
                            variant="danger"
                            size="sm"
                            onClick={() =>
                              {
                                setReviewNote("");
                                setReviewingPolicy({ policy, decision: "reject", activate: false });
                              }
                            }
                          >
                            <XCircle className="h-3 w-3" />
                            Reject
                          </Button>
                        </>
                      )}

                      {isAdmin && isEditableDraft && policy.created_by === user?.id && (
                        <Badge tone="warning">
                          Separate admin approval required (cannot self-approve)
                        </Badge>
                      )}

                      {!isAdmin && isEditableDraft && (
                        <Badge tone="warning">Admin approval required</Badge>
                      )}

                      {canMutate && policy.policy_status === "active" && (
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => disableMutation.mutate(policy.id)}
                        >
                          <Ban className="h-3 w-3" />
                          Disable
                        </Button>
                      )}

                      {canMutate && !isRevoked && (
                        <Button
                          variant="danger"
                          size="sm"
                          onClick={() => {
                            setRevokeReason("");
                            setRevokingPolicy(policy);
                          }}
                        >
                          <ShieldAlert className="h-3 w-3" />
                          Revoke
                        </Button>
                      )}
                    </div>
                  </div>

                  <div className="grid gap-2 text-xs text-text-secondary sm:grid-cols-3">
                    <div>
                      <span className="text-text-muted">Allowed Labs:</span>{" "}
                      <span className="font-mono text-text-primary">
                        {policy.allowed_lab_identifiers.join(", ")}
                      </span>
                    </div>
                    <div>
                      <span className="text-text-muted">Allowed Hostnames:</span>{" "}
                      <span className="font-mono text-text-primary">
                        {policy.allowed_hostnames.length ? policy.allowed_hostnames.join(", ") : "None"}
                      </span>
                    </div>
                    <div>
                      <span className="text-text-muted">Allowed Paths:</span>{" "}
                      <span className="font-mono text-text-primary">
                        {policy.allowed_path_prefixes.join(", ")}
                      </span>
                    </div>
                    <div>
                      <span className="text-text-muted">Excluded (Deny-Wins):</span>{" "}
                      <span className="font-mono text-text-primary">
                        {policy.excluded_paths.length ? policy.excluded_paths.join(", ") : "None"}
                      </span>
                    </div>
                  </div>

                  {policy.revocation_reason && (
                    <p className="rounded border border-status-critical/30 bg-status-critical/10 px-3 py-1.5 text-xs text-status-critical">
                      Revoked: {policy.revocation_reason}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </CardContent>

      <ScopePolicyFormModal
        open={modalOpen}
        initialPolicy={editingPolicy}
        defaultLabHost={defaultLabHost}
        onClose={() => {
          setModalOpen(false);
          setEditingPolicy(null);
        }}
        onSubmit={async (payload) => {
          if (editingPolicy) {
            await updateMutation.mutateAsync({ id: editingPolicy.id, payload });
          } else {
            await createMutation.mutateAsync(payload);
          }
        }}
      />

      <ConfirmModal
        open={Boolean(reviewingPolicy)}
        title={
          reviewingPolicy?.decision === "approve"
            ? `Approve Policy v${reviewingPolicy.policy.version}`
            : `Reject Policy v${reviewingPolicy?.policy.version}`
        }
        description={
          reviewingPolicy?.decision === "approve"
            ? "Approving and activating this policy sets it as the active governance policy for this target (disabling any prior active version). No network activity is triggered."
            : "Rejecting marks this version as revoked and disabled. A new draft version will be required."
        }
        confirmLabel={reviewingPolicy?.decision === "approve" ? "Approve & Activate" : "Reject"}
        variant={reviewingPolicy?.decision === "reject" ? "danger" : "primary"}
        onCancel={() => setReviewingPolicy(null)}
        onConfirm={() => {
          if (reviewingPolicy && reviewNote.trim().length >= 10) {
            reviewMutation.mutate({
              id: reviewingPolicy.policy.id,
              decision: reviewingPolicy.decision,
              activate: reviewingPolicy.activate,
              reviewNote: reviewNote.trim(),
            });
          }
        }}
      >
        <label className="block space-y-1 text-xs text-text-secondary">
          Review rationale (minimum 10 characters)
          <textarea
            className="w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-text-primary"
            minLength={10}
            maxLength={1000}
            value={reviewNote}
            onChange={(event) => setReviewNote(event.target.value)}
          />
        </label>
      </ConfirmModal>

      <ConfirmModal
        open={Boolean(revokingPolicy)}
        title={`Revoke Scope Policy v${revokingPolicy?.version}`}
        description="Revocation immediately disables the policy and cannot be undone."
        confirmLabel="Revoke Policy"
        variant="danger"
        onCancel={() => setRevokingPolicy(null)}
        onConfirm={() => {
          if (revokingPolicy && revokeReason.trim().length >= 5) {
            revokeMutation.mutate({ id: revokingPolicy.id, reason: revokeReason.trim() });
          }
        }}
      >
        <Input
          aria-label="Revocation reason"
          placeholder="Mandatory reason (min 5 characters)..."
          value={revokeReason}
          onChange={(e) => setRevokeReason(e.target.value)}
        />
      </ConfirmModal>
    </Card>
  );
}
