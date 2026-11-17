import axios from 'axios';

export const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api';
const api = axios.create({ baseURL: API_BASE, withCredentials: true, timeout: 120000 });
api.interceptors.request.use((config) => {
  const user = JSON.parse(localStorage.getItem('aidso-user') || 'null');
  if (user?.refreshToken) config.headers.Authorization = `Bearer ${user.refreshToken}`;
  return config;
});
export const errorMessage = (error) => {
  const detail = error.response?.data?.detail;
  return typeof detail === 'string' ? detail : error.message || 'Request failed';
};
// Agent replies arrive as newline-delimited JSON so tool calls can be shown while they run.
export async function streamAgent(projectId, body, onEvent, signal) {
  const user = JSON.parse(localStorage.getItem('aidso-user') || 'null');
  const response = await fetch(`${API_BASE}/projects/${encodeURIComponent(projectId)}/agent/stream`, {
    method: 'POST', credentials: 'include', signal,
    headers: { 'Content-Type': 'application/json', ...(user?.refreshToken ? { Authorization: `Bearer ${user.refreshToken}` } : {}) },
    body: JSON.stringify(body),
  });
  if (!response.ok || !response.body) {
    const detail = await response.json().then(data => data.detail, () => null);
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${response.status})`);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const lines = buffer.split('\n');
    buffer = done ? '' : lines.pop();
    lines.filter(line => line.trim()).forEach(line => onEvent(JSON.parse(line)));
    if (done) break;
  }
}
export async function downloadFile(path, filename) {
  const response = await api.get(path, { responseType: 'blob' });
  saveBlob(response.data, filename);
}
export function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export default api;
