import Constants from 'expo-constants';
import { Platform } from 'react-native';

const PORT = 8010;
const OFFLINE = 'Serveur Badil injoignable. Vérifiez qu\'il est lancé et que vous êtes sur le même réseau.';

function apiBase() {
  if (process.env.EXPO_PUBLIC_API_URL) return process.env.EXPO_PUBLIC_API_URL;
  if (Platform.OS === 'web') return `${window.location.protocol}//${window.location.hostname}:${PORT}`;
  const host = Constants.expoConfig?.hostUri?.split(':')[0];
  return `http://${host || 'localhost'}:${PORT}`;
}

export const API_BASE = apiBase();

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function errorMessage(data, status) {
  if (typeof data?.detail === 'string') return data.detail;
  if (status === 422) return 'Vérifiez les champs saisis.';
  return 'Une erreur est survenue, réessayez.';
}

async function request(path, { method = 'GET', body, token } = {}) {
  const headers = { Accept: 'application/json' };
  if (body) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, { method, headers, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new ApiError(OFFLINE, 0);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(errorMessage(data, response.status), response.status);
  return data;
}

async function audioForm(uri, language) {
  const form = new FormData();
  if (Platform.OS === 'web') {
    const blob = await (await fetch(uri)).blob();
    const ext = (blob.type.split('/')[1] || 'webm').split(';')[0];
    form.append('audio', blob, `voice.${ext}`);
  } else {
    form.append('audio', { uri, name: 'voice.m4a', type: 'audio/m4a' });
  }
  form.append('language', language);
  return form;
}

async function upload(path, form, token) {
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: 'POST', headers: { Accept: 'application/json', Authorization: `Bearer ${token}` }, body: form,
    });
  } catch {
    throw new ApiError(OFFLINE, 0);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(errorMessage(data, response.status), response.status);
  return data;
}

export const api = {
  health: () => request('/health'),
  register: (email, name, password) => request('/auth/register', { method: 'POST', body: { email, name, password } }),
  login: (email, password) => request('/auth/login', { method: 'POST', body: { email, password } }),
  logout: (token) => request('/auth/logout', { method: 'POST', token }),
  forgot: (email) => request('/auth/forgot', { method: 'POST', body: { email } }),
  reset: (email, code, password) => request('/auth/reset', { method: 'POST', body: { email, code, password } }),
  me: (token) => request('/me', { token }),
  conversations: (token) => request('/conversations', { token }),
  createConversation: (token) => request('/conversations', { method: 'POST', body: {}, token }),
  rename: (token, id, title) => request(`/conversations/${id}`, { method: 'PATCH', body: { title }, token }),
  remove: (token, id) => request(`/conversations/${id}`, { method: 'DELETE', token }),
  messages: (token, id) => request(`/conversations/${id}/messages`, { token }),
  send: (token, id, text, profile, location) =>
    request(`/conversations/${id}/messages`, { method: 'POST', body: { text, profile, location: location || null }, token }),
  transcribe: async (token, uri, language) => upload('/transcribe', await audioForm(uri, language), token),
  pharmacies: (token, lat, lon, kind) =>
    request(`/pharmacies?${new URLSearchParams({ lat, lon, kind })}`, { token }),
};
