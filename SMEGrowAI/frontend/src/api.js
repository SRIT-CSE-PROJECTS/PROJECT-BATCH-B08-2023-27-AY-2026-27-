import axios from "axios";

const api = axios.create({ baseURL: import.meta.env.VITE_API_URL });

// attach the login token to every request automatically
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

export function errorMessage(err) {
  return err.response?.data?.error || err.response?.data?.msg || "Something went wrong. Please try again.";
}

export default api;