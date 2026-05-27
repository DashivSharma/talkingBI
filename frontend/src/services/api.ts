import axios from "axios";
import { toast } from "sonner";

const API_URL =
  import.meta.env.VITE_API_URL || "http://localhost:8000";

const api = axios.create({
  baseURL: API_URL,
  timeout: 120000,
  headers: {
    "Content-Type": "application/json",
  },
});


// REQUEST INTERCEPTOR
api.interceptors.request.use((config) => {
  const stored = localStorage.getItem("talking-bi-auth");

  if (stored) {
    try {

      const { state } = JSON.parse(stored);

      if (state?.token && config.headers) {
        config.headers.Authorization = `Bearer ${state.token}`;
      }

      if (state?.organization?.id && config.headers) {
        config.headers["X-Org-Id"] = state.organization.id;
      }

      if (state?.organization?.org_id && config.headers) {
        config.headers["X-Org-Id"] = state.organization.org_id;
      }

    } catch (e) {

      console.error(
        "Auth parse error",
        e
      );

    }
  }

  return config;
});


// RESPONSE INTERCEPTOR
api.interceptors.response.use(

  (response) => response,

  (error) => {

    if (error.response?.status === 401) {

      localStorage.removeItem(
        "talking-bi-auth"
      );

      toast.error(
        "Session expired. Please log in again."
      );

      setTimeout(() => {

        window.location.href = "/login";

      },1000);

    }

    else if (
      error.response?.status >= 500
    ) {

      toast.error(
        "Server error. Please try again later."
      );

    }

    else if(error.response?.data?.detail){

      toast.error(
        error.response.data.detail
      );

    }

    return Promise.reject(error);

  }

);

export default api;



/*
========================
AUTH APIs
========================
*/

export const authApi = {

  login: (data: {
    email: string;
    password: string;
  }) =>
    api.post(
      "/api/v1/auth/login",
      data
    ),

  me: (token?: string) => api.get("/api/v1/auth/me", token ? { headers: { Authorization: `Bearer ${token}` } } : {}),

  register: (data: {
    company_name: string;
    company_slug: string;
    admin_email: string;
    admin_password: string;
    admin_full_name: string;
  }) =>
    api.post("/api/v1/company/register", data),

};



/*
========================
DATA SOURCE APIs
========================
*/

export const dataSourcesApi = {

  list: () =>

    api.get(
      "/api/v1/metadata/data-sources"
    ),

  create: (data: {
    name:string;
    source_type:string;
    connection_string:string;
  }) =>

    api.post(
      "/api/v1/metadata/data-sources",
      data
    ),

  validate: (id: string) =>

    api.post(
      `/api/v1/metadata/data-sources/${id}/validate`
    ),

  ingest: (id: string) =>

    api.post(
      `/api/v1/metadata/data-sources/${id}/ingest`
    ),

  delete: (id: string) =>

    api.delete(
      `/api/v1/metadata/data-sources/${id}`
    ),

};



/*
========================
BI APIs
========================
*/

export const biApi = {

  ask: (
    query: string,
    page_size: number = 50,
    history: {role: string, content: string}[] = []
  ) =>
    api.post("/api/v1/bi/ask", {
      query: query,
      page_size: page_size,
      history: history,
    }),

  generateDashboard: () =>
    api.post("/api/v1/bi/generate-dashboard", {}),

  getPinnedCharts: () =>
    api.get("/api/v1/bi/pinned-charts"),

  pinChart: (title: string, chart_spec: any) =>
    api.post("/api/v1/bi/pinned-charts", { title, chart_spec }),

  unpinChart: (id: number) =>
    api.delete(`/api/v1/bi/pinned-charts/${id}`),
};



/*
========================
QUERY HISTORY APIs
========================
*/

export const historyApi = {

  list: (
    params?:Record<
      string,
      string | number
    >
  ) =>

    api.get(
      "/api/v1/bi/history",
      {
        params
      }
    ),

};