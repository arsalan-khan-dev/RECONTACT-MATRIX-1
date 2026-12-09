import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { PermissionDenied } from "../../components/ui/PermissionDenied";
import { Select } from "../../components/ui/Select";
import { ErrorState } from "../../components/ui/States";
import { ApiClientError, apiClient } from "../../lib/apiClient";
import type { AssessmentDetailRead } from "../../types/phase3";
import { useAuth } from "../auth/AuthContext";

function isForbidden(error: unknown): boolean {
  return error instanceof ApiClientError && error.status === 403;
}

export function SyntheticProfilesPanel({ assessment }: { assessment: AssessmentDetailRead }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [selectedProfileId, setSelectedProfileId] = useState("");
  const [resultMessage, setResultMessage] = useState<string | null>(null);
  const canWrite = user?.role === "admin" || user?.role === "analyst";
  const isTerminal = assessment.status === "completed" || assessment.status === "cancelled";

  const profilesQuery = useQuery({
    queryKey: ["synthetic-profiles"],
    queryFn: () => apiClient.listSyntheticProfiles(),
  });
  const profiles = (profilesQuery.data?.profiles ?? []).filter((profile) =>
    profile.compatible_assessment_types.includes(assessment.assessment_type),
  );
  const selectedProfile =
    profiles.find((profile) => profile.profile_id === selectedProfileId) ?? profiles[0];
  const applyMutation = useMutation({
    mutationFn: () => {
      if (!selectedProfile) throw new Error("Choose a compatible synthetic profile.");
      return apiClient.applySyntheticProfile(assessment.id, {
        profile_id: selectedProfile.profile_id,
      });
    },
    onSuccess: async (result) => {
      setResultMessage(
        result.created_count
          ? `Added ${result.created_count} synthetic finding fixtures.`
          : `All ${result.fixture_count} selected fixtures already exist on this assessment.`,
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["assessment-summary", assessment.id] }),
        queryClient.invalidateQueries({ queryKey: ["findings"] }),
        queryClient.invalidateQueries({ queryKey: ["risk-summary"] }),
      ]);
    },
  });

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>Safe Synthetic Profiles</CardTitle>
          <p className="mt-1 text-xs text-text-secondary">
            Built-in fixture data adds synthetic findings only. It never scans or contacts the
            assessment target.
          </p>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {profilesQuery.isLoading && (
          <p role="status" className="text-xs text-text-secondary">Loading synthetic profiles...</p>
        )}
        {profilesQuery.isError && (
          isForbidden(profilesQuery.error)
            ? <PermissionDenied message="Your role cannot view synthetic profiles." />
            : <ErrorState
                title="Synthetic Profiles Unavailable"
                message={profilesQuery.error.message}
                onRetry={() => profilesQuery.refetch()}
              />
        )}
        {profilesQuery.isSuccess && profiles.length === 0 && (
          <p className="text-xs text-text-secondary">
            No built-in profiles match this assessment type.
          </p>
        )}
        {selectedProfile && (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="info">Fixture-only</Badge>
              <Badge>Version {selectedProfile.version}</Badge>
              <Badge>{selectedProfile.fixtures.length} fixtures</Badge>
            </div>
            <p className="text-xs text-text-secondary">{selectedProfile.description}</p>
            <ul className="space-y-2">
              {selectedProfile.fixtures.map((fixture) => (
                <li
                  key={fixture.fixture_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-surface px-3 py-2 text-xs"
                >
                  <span>{fixture.title}</span>
                  <span className="flex items-center gap-2 text-text-muted">
                    <Badge>{fixture.severity}</Badge>
                    <code>{fixture.fixture_id}</code>
                  </span>
                </li>
              ))}
            </ul>
            <p className="text-xs text-text-secondary">
              Added records retain profile and fixture provenance and can be triaged through the
              standard finding review workflow.
            </p>
            {canWrite ? (
              <div className="flex flex-wrap items-end gap-3 border-t border-border pt-3">
                <div className="w-full max-w-sm">
                  <label htmlFor="synthetic-profile-select" className="mb-1 block text-xs text-text-muted">
                    Profile
                  </label>
                  <Select
                    id="synthetic-profile-select"
                    aria-label="Synthetic assessment profile"
                    value={selectedProfile.profile_id}
                    onChange={(event) => {
                      setSelectedProfileId(event.target.value);
                      setResultMessage(null);
                    }}
                  >
                    {profiles.map((profile) => (
                      <option key={profile.profile_id} value={profile.profile_id}>
                        {profile.name}
                      </option>
                    ))}
                  </Select>
                </div>
                <Button
                  size="sm"
                  loading={applyMutation.isPending}
                  disabled={isTerminal || !selectedProfile || profilesQuery.isError}
                  onClick={() => {
                    setResultMessage(null);
                    applyMutation.mutate();
                  }}
                >
                  Add synthetic fixtures
                </Button>
              </div>
            ) : (
              <Badge>Read-Only (Viewer)</Badge>
            )}
            {canWrite && isTerminal && (
              <p className="text-xs text-text-muted">
                Completed and cancelled assessments are read-only.
              </p>
            )}
            {applyMutation.isError && (
              isForbidden(applyMutation.error)
                ? <PermissionDenied message="Your role cannot add synthetic fixtures." />
                : <ErrorState
                    title="Fixture Application Failed"
                    message={applyMutation.error.message}
                  />
            )}
            {resultMessage && (
              <div className="flex flex-wrap items-center gap-3 text-xs" role="status">
                <span>{resultMessage}</span>
                <Link
                  to={`/findings?assessment_id=${assessment.id}`}
                  className="text-brand hover:underline"
                >
                  Review findings
                </Link>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}
