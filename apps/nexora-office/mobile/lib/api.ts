import { getFirebaseAuth } from "@/lib/firebase";

const API_BASE_URL = (process.env.EXPO_PUBLIC_NEXORA_API_URL ?? "").replace(/\/+$/, "");

export type ServiceDiagnostic = {
  status: "healthy" | "degraded" | "unavailable";
  latency_ms: number | null;
  checked_at: string;
};

export type OfficeApplication = {
  id: string;
  name: string;
  kind: string;
  description: string;
  status: string;
  route_count: number;
};

export type OfficeOverview = {
  status: "healthy" | "degraded" | "unavailable";
  checked_at: string;
  diagnostics: {
    database: ServiceDiagnostic;
    firebase: ServiceDiagnostic;
    api: ServiceDiagnostic;
  };
  applications: OfficeApplication[];
  operator: { email: string; role: string };
};

export type OfficePrincipal = { user_id: string; email: string; role: string; enabled: boolean; last_authenticated_at: string | null };
export type OfficeRole = { value: string; label: string };
export type OfficePrincipalInventory = { principals: OfficePrincipal[]; roles: OfficeRole[] };

export async function officeApi<T>(path: string, options: { method?: "GET" | "PATCH" | "POST"; body?: unknown; headers?: Record<string, string> } = {}): Promise<T> {
  if (!API_BASE_URL) throw new Error("EXPO_PUBLIC_NEXORA_API_URL belum dikonfigurasi.");
  const user = getFirebaseAuth().currentUser;
  if (!user) throw new Error("Sesi login tidak ditemukan. Silakan login kembali.");
  const token = await user.getIdToken();
  const response = await fetch(`${API_BASE_URL}/api/v1/control-center/${path.replace(/^\/+/, "")}`, {
    method: options.method ?? "GET",
    headers: { Accept: "application/json", Authorization: `Bearer ${token}`, ...(options.body === undefined ? {} : { "Content-Type": "application/json" }), ...options.headers },
    ...(options.body === undefined ? {} : { body: JSON.stringify(options.body) }),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = typeof payload.detail === "string" ? payload.detail : "Permintaan ke Nexora API gagal.";
    const error = new Error(message) as Error & { status: number };
    error.status = response.status;
    throw error;
  }
  return payload as T;
}

export function getOfficeOverview() {
  return officeApi<OfficeOverview>("overview/");
}

export function getOfficePrincipals() {
  return officeApi<OfficePrincipalInventory>("principals/");
}

export function updateOfficePrincipal(input: { user_id: string; role?: string; enabled?: boolean }) {
  return officeApi<OfficePrincipal>("principals/", { method: "PATCH", body: input });
}


// Control Center security DTOs deliberately exclude provider claims and raw device identifiers.
export type OfficeSecurityEvent = {
  event_type: string;
  occurred_at: string;
  user_id: string;
  email: string;
  device: { display_name: string; platform: string } | null;
};

export type OfficeSecurityDevice = {
  id: string;
  user_id: string;
  email: string;
  display_name: string;
  platform: string;
  first_seen_at: string;
  last_seen_at: string;
  trusted_at: string | null;
  revoked_at: string | null;
};

export type OfficeSecurityOverview = {
  checked_at: string;
  summary: { login_events_returned: number; active_devices: number; revoked_devices: number };
  events: OfficeSecurityEvent[];
  devices: OfficeSecurityDevice[];
};

export function getOfficeSecurityOverview(limit = 30) {
  return officeApi<OfficeSecurityOverview>(`security/?limit=${encodeURIComponent(String(limit))}`);
}


export type OfficeAuditEvent = {
  id: string;
  event_type: string;
  success: boolean;
  occurred_at: string;
  actor: { user_id: string; email: string } | null;
  target: { user_id: string; email: string } | null;
  metadata_summary: Record<string, string | boolean | number | null>;
};

export type OfficeAuditResult = {
  events: OfficeAuditEvent[];
  pagination: { page: number; page_size: number; total: number; total_pages: number };
  event_types: { value: string; label: string }[];
};

export type OfficeAuditFilters = {
  page?: number;
  page_size?: number;
  event_type?: string;
  success?: "true" | "false" | "";
  actor?: string;
  target?: string;
  occurred_after?: string;
  occurred_before?: string;
};

export function getOfficeAudit(filters: OfficeAuditFilters = {}) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  const query = params.toString();
  return officeApi<OfficeAuditResult>(`audit/${query ? `?${query}` : ""}`);
}


export type OfficeOperationalAlert = {
  id: string;
  severity: "critical" | "warning";
  source: string;
  title: string;
  message: string;
  occurred_at: string;
};

export type OfficeOperationsSnapshot = {
  checked_at: string;
  status: "healthy" | "degraded" | "unavailable";
  window: { hours: number; started_at: string };
  diagnostics: {
    database: ServiceDiagnostic;
    firebase: ServiceDiagnostic;
    api: ServiceDiagnostic;
  };
  metrics: { api_route_count: number | null; failed_audit_events_24h: number | null; background_jobs: { queues_monitored: number; jobs_total: number; pending: number; processing: number; failed: number; stale_processing: number; overdue_pending: number } | null; scheduler: { schedules_monitored: number; configured: number; unconfigured: number; overdue: number; failed: number; invalid_config: number } | null };
  job_monitoring: { status: "healthy" | "degraded" | "unavailable"; queues_monitored: number };
  scheduler_monitoring: { status: "healthy" | "degraded" | "unconfigured" | "awaiting_first_run" | "unavailable"; schedules_monitored: number };
  alerts: OfficeOperationalAlert[];
  alert_count: number;
  note: string;
};

export function getOfficeOperations() {
  return officeApi<OfficeOperationsSnapshot>("operations/");
}


export type OfficeIntegration = {
  id: string;
  name: string;
  kind: string;
  status: "registered" | "no_routes" | "configured" | "not_configured" | "unavailable";
  route_count: number | null;
  status_basis: string;
  checked_at: string;
  health_check_performed: boolean;
};

export type OfficeSyncWorkflow = {
  id: string;
  name: string;
  source: string;
  target: string;
  classification: string;
  tracking_status: "not_cross_app_sync" | "asset_pipeline_only";
  evidence: string;
  monitoring_note: string;
};

export type OfficeIntegrationsSnapshot = {
  checked_at: string;
  summary: {
    applications_total: number;
    applications_with_routes: number;
    applications_without_routes: number;
    firebase_configuration: string;
  };
  integrations: OfficeIntegration[];
  sync_monitoring: {
    status: "discovery_only";
    metrics_available: false;
    message: string;
    observed_workflows: OfficeSyncWorkflow[];
    next_instrumentation_scope: string;
  };
  limitations: string[];
};

export function getOfficeIntegrations() {
  return officeApi<OfficeIntegrationsSnapshot>("integrations/");
}


export type OfficeJobQueue = {
  id: string;
  application: string;
  name: string;
  status: "healthy" | "degraded";
  stale_after_minutes: number;
  jobs_total: number;
  counts: {
    pending: number;
    processing: number;
    succeeded: number;
    failed: number;
    cancelled: number;
    retrying: number;
    stale_processing: number;
    overdue_pending: number;
  };
};

export type OfficeJobFailure = {
  id: string;
  queue_id: string;
  application: string;
  queue_name: string;
  attempts: number;
  failed_at: string;
  error_present: boolean;
};

export type OfficeWorkerExecution = {
  status: "running" | "stale_running" | "succeeded" | "failed";
  last_started_at: string;
  last_finished_at: string | null;
  last_success_at: string | null;
  run_count: number;
  last_error_type: string | null;
};

export type OfficeWorkerComponent = {
  id: string;
  application: string;
  name: string;
  component_type: "worker" | "scheduler";
  status: "never_seen" | "degraded" | "running" | "healthy";
  instances: OfficeWorkerExecution[];
};

export type OfficeWorkerMonitoring = {
  checked_at: string;
  status: "healthy" | "degraded";
  summary: {
    components_monitored: number;
    components_seen: number;
    components_never_seen: number;
    components_degraded: number;
  };
  components: OfficeWorkerComponent[];
  limitations: string[];
};

export type OfficeSchedule = {
  id: string;
  application: string;
  name: string;
  status: "unconfigured" | "invalid_config" | "awaiting_first_run" | "overdue" | "failed" | "on_schedule";
  interval_seconds: number | null;
  grace_seconds: number | null;
  last_started_at: string | null;
  last_finished_at: string | null;
  last_success_at: string | null;
  last_execution_status: "running" | "succeeded" | "failed" | null;
  next_due_at: string | null;
  late_by_seconds: number | null;
  configuration: { interval: string; grace: string };
};

export type OfficeScheduleMonitoring = {
  checked_at: string;
  status: "healthy" | "degraded" | "unconfigured" | "awaiting_first_run";
  summary: {
    schedules_monitored: number;
    configured: number;
    unconfigured: number;
    overdue: number;
    failed: number;
    invalid_config: number;
  };
  schedules: OfficeSchedule[];
  limitations: string[];
};

export type OfficeJobsSnapshot = {
  checked_at: string;
  status: "healthy" | "degraded";
  summary: {
    queues_monitored: number;
    jobs_total: number;
    pending: number;
    processing: number;
    succeeded: number;
    failed: number;
    cancelled: number;
    retrying: number;
    stale_processing: number;
    overdue_pending: number;
  };
  queues: OfficeJobQueue[];
  recent_failures: OfficeJobFailure[];
  alerts: OfficeOperationalAlert[];
  limitations: string[];
  worker_monitoring: OfficeWorkerMonitoring;
  schedule_monitoring: OfficeScheduleMonitoring;
};

export function getOfficeJobs() {
  return officeApi<OfficeJobsSnapshot>("jobs/");
}

export type OfficeNexverseUploadFailure = {
  id: string;
  status: string;
  asset_type: string;
  occurred_at: string;
  error_present: boolean;
  malware_scan_status: string;
};

export type OfficeNexverseTransferProgress = {
  id: string;
  asset_type: string;
  acknowledged_bytes: number;
  expected_bytes: number;
  progress_percent: number | null;
  state: "in_progress" | "awaiting_completion" | "not_started";
  progress_source: "provider_acknowledged_offset";
};

export type OfficeNexverseRecoveryPolicy = {
  action: "none" | "reconcile_provider_status";
  action_label: string;
  reason_code: string;
  reason: string;
  retry_transfer_allowed: false;
};

export type OfficeNexverseTransferIncident = {
  id: string;
  session_id: string;
  failure_stage: string;
  error_type: string;
  occurred_at: string;
  correlation_id: string | null;
  recovery_policy: OfficeNexverseRecoveryPolicy;
};

export type OfficeNexverseOperatorAction = {
  id: string;
  session_id: string;
  action_type: string;
  status: "processing" | "completed";
  response_status: number | null;
  actor_email: string;
  occurred_at: string;
};

export type OfficeOperatorActionMonitoring = {
  checked_at?: string;
  status: "healthy" | "degraded" | "unavailable";
  summary: {
    idempotency_conflicts_24h: number;
    failed_reconciliations_1h: number;
    operators_with_action_burst_1h: number;
    actions_by_burst_operators_1h: number;
    alerts: number;
  } | null;
  alerts: { id: string; severity: "warning"; title: string; count: number; message: string }[];
  limitations: string[];
};

export type OfficeNexverseUploadsSnapshot = {
  checked_at: string;
  status: "healthy" | "degraded";
  summary: {
    sessions_total: number;
    created: number;
    verifying: number;
    uploaded: number;
    processing: number;
    ready: number;
    failed: number;
    rejected: number;
    expired: number;
    expired_but_open: number;
    stale_verification: number;
    stale_processing: number;
    resumable_sessions: number;
    transfer_in_progress: number;
    transfer_awaiting_completion: number;
    transfer_not_started: number;
    processing_failures: number;
  };
  transfer_progress: OfficeNexverseTransferProgress[];
  transfer_incidents: OfficeNexverseTransferIncident[];
  actions: { can_reconcile: boolean; can_view_action_history: boolean };
  operator_actions: OfficeNexverseOperatorAction[];
  operator_action_monitoring: OfficeOperatorActionMonitoring | null;
  recent_failures: OfficeNexverseUploadFailure[];
  alerts: { id: string; severity: "warning" | "critical"; title: string; count: number; message: string }[];
  limitations: string[];
};

export function getOfficeNexverseUploads() {
  return officeApi<OfficeNexverseUploadsSnapshot>("uploads/");
}

export function reconcileOfficeNexverseUpload(sessionId: string, idempotencyKey: string) {
  return officeApi<{
    session_id: string;
    acknowledged_bytes: number;
    expected_bytes: number;
    complete: boolean;
    asset_status: string;
    detail: string;
  }>(`uploads/${encodeURIComponent(sessionId)}/reconcile/`, {
    method: "POST",
    body: {},
    headers: { "Idempotency-Key": idempotencyKey },
  });
}


export type OfficeSecurityIncident = {
  id: string;
  alert_id: string;
  source: string;
  severity: "critical" | "warning" | "info";
  title: string;
  summary: string;
  status: "open" | "acknowledged" | "investigating" | "resolved" | "false_positive";
  assigned_to: { user_id: string; email: string } | null;
  created_by: string;
  notes: string;
  resolution_code: string | null;
  created_at: string;
  updated_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
  acknowledgement_due_at: string | null;
  resolution_due_at: string | null;
  escalation_level: number;
  escalated_at: string | null;
};

export type OfficeIncidentNotification = {
  id: string;
  incident_id: string;
  level: number;
  title: string;
  body: string;
  created_at: string;
  read_at: string | null;
  push_delivery: {
    status: "sent" | "pending" | "partial" | "failed" | "skipped" | "not_registered";
    devices: number;
    counts: Record<string, number>;
  };
};

export type OfficeSecurityIncidentsSnapshot = {
  checked_at: string;
  signals: { id: string; severity: "warning"; title: string; count: number; message: string }[];
  incidents: OfficeSecurityIncident[];
  notifications: OfficeIncidentNotification[];
  unread_notification_count: number;
  assignable_operators: { user_id: string; email: string; role: string }[];
  actions: { can_manage: boolean; can_read_notifications: boolean };
  limitations: string[];
};

export function getOfficeSecurityIncidents(status?: OfficeSecurityIncident["status"]) {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return officeApi<OfficeSecurityIncidentsSnapshot>(`incidents/${query}`);
}

export function createOfficeSecurityIncident(alertId: string) {
  return officeApi<{ incident: OfficeSecurityIncident; created: boolean }>("incidents/", {
    method: "POST",
    body: { alert_id: alertId },
  });
}

export function updateOfficeSecurityIncident(
  incidentId: string,
  input: { status?: OfficeSecurityIncident["status"]; assigned_to_user_id?: string | null; note?: string; resolution_code?: string },
) {
  return officeApi<{ incident: OfficeSecurityIncident }>(`incidents/${encodeURIComponent(incidentId)}/`, {
    method: "PATCH",
    body: input,
  });
}


export function markOfficeIncidentNotificationRead(notificationId: string) {
  return officeApi<{ id: string; read_at: string }>(
    `incident-notifications/${encodeURIComponent(notificationId)}/read/`,
    { method: "POST" },
  );
}


export type IdentityPushTokenResult = {
  data: { id: string; display_name: string; platform: string; push_enabled: boolean; push_token_updated_at: string | null };
};

async function identityApi<T>(path: string, options: { method?: "POST" | "DELETE"; body?: unknown } = {}): Promise<T> {
  if (!API_BASE_URL) throw new Error("EXPO_PUBLIC_NEXORA_API_URL belum dikonfigurasi.");
  const user = getFirebaseAuth().currentUser;
  if (!user) throw new Error("Sesi login tidak ditemukan. Silakan login kembali.");
  const token = await user.getIdToken();
  const response = await fetch(`${API_BASE_URL}/api/v1/identity/${path}`, {
    method: options.method ?? "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    ...(options.body === undefined ? {} : { body: JSON.stringify(options.body) }),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(typeof payload.detail === "string" ? payload.detail : "Permintaan Identity API gagal.") as Error & { status: number };
    error.status = response.status;
    throw error;
  }
  return payload as T;
}

export function registerOfficePushToken(input: { device_id: string; push_token: string; platform: "android" | "ios"; display_name: string }) {
  return identityApi<IdentityPushTokenResult>("devices/push-token/", { method: "POST", body: input });
}

export function disableOfficePushToken(device_id: string) {
  return identityApi<{ status: "disabled" }>("devices/push-token/", { method: "DELETE", body: { device_id } });
}
