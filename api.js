export const API_BASE = "http://127.0.0.1:8000"; // change to your machine IP for device testing
export async function fetchToday() {
  const res = await fetch(`${API_BASE}/fixtures/today`);
  if (!res.ok) throw new Error("Failed to fetch fixtures");
  return res.json();
}
