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

export async function officeApi<T>(path: string): Promise<T> {
  if (!API_BASE_URL) throw new Error("EXPO_PUBLIC_NEXORA_API_URL belum dikonfigurasi.");
  const user = getFirebaseAuth().currentUser;
  if (!user) throw new Error("Sesi login tidak ditemukan. Silakan login kembali.");
  const token = await user.getIdToken();
  const response = await fetch(`${API_BASE_URL}/api/v1/control-center/${path.replace(/^\/+/, "")}`, {
    method: "GET",
    headers: { Accept: "application/json", Authorization: `Bearer ${token}` },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = typeof payload.detail === "string" ? payload.detail : "Permintaan ke Nexora API gagal.";
    throw new Error(message);
  }
  return payload as T;
}

export function getOfficeOverview() {
  return officeApi<OfficeOverview>("overview/");
}
