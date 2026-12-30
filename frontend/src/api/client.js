import axios from 'axios';

// Must match AuthContext.jsx. In dev bypass mode a 401 should never hard-redirect
// the page to /login (the provider will re-establish the bypass session itself).
const DEV_BYPASS_AUTH = import.meta.env.VITE_DEV_BYPASS_AUTH === 'true';

const getBaseURL = () => {
  if (import.meta.env.VITE_API_URL) return import.meta.env.VITE_API_URL;
  if (typeof window !== 'undefined' && !['localhost', '127.0.0.1'].includes(window.location.hostname)) {
    // Deployed (e.g. Vercel): call the backend on the same origin.
    return '/api/v1';
  }
  return 'http://localhost:8000/api/v1';
};

// Uploaded files come back as "/uploads/<name>" (local storage on the backend). The site and the
// backend can live on different hosts (Vercel + Render), so point such paths at the backend.
export function fileUrl(url) {
  if (!url || !url.startsWith('/') || url.startsWith('//')) return url;
  const base = getBaseURL();
  if (!/^https?:\/\//.test(base)) return url; // same host as the site
  return new URL(base).origin + url;
}

const api = axios.create({
  baseURL: getBaseURL(),
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      // Only bounce to login if a session existed and expired. Anonymous/public
      // calls (e.g. loading the university directory on the register page) must
      // not be redirected.
      if (localStorage.getItem('token')) {
        localStorage.removeItem('token');
        localStorage.removeItem('user');
        if (!DEV_BYPASS_AUTH) window.location.href = '/login';
      }
    }
    return Promise.reject(err);
  }
);

// Auth
export const authApi = {
  register: (data) => api.post('/auth/register', data),
  login: (email, password) => api.post('/auth/login', new URLSearchParams({ username: email, password }), {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  }),
  me: () => api.get('/auth/me'),
  deleteAccount: () => api.delete('/auth/me'),
  updateProfile: (data) => api.patch('/auth/me', data),
  resetPassword: (data) => api.post('/auth/reset-password', data),
  changePassword: (data) => api.post('/auth/change-password', data),
  requestOtp: (email, purpose = 'verify') => api.post('/auth/request-otp', { email, purpose }),
  verifyOtp: (email, code, purpose = 'verify') => api.post('/auth/verify-otp', { email, code, purpose }),
  loginRequestCode: (email, password) => api.post('/auth/login/request-code', { email, password }),
  loginVerify: (email, code) => api.post('/auth/login/verify', { email, code }),
};

/** Pages loop over lists, so any other answer is a failed request, not a crash. */
const requireList = (res) => {
  if (!Array.isArray(res.data)) throw new Error('The server did not send a list');
  return res;
};

// Problems
export const problemsApi = {
  list: (params = {}) => api.get('/problems', { params }).then(requireList),
  get: (id) => api.get(`/problems/${id}`),
  create: (data) => api.post('/problems', data),
  remove: (id, reason) => api.delete(`/problems/${id}`, { data: { reason } }),
  update: (id, data) => api.patch(`/problems/${id}`, data),
  delete: (id) => api.delete(`/problems/${id}`),
  // Public totals only; the one problem endpoint that works without login.
  stats: () => api.get('/problems/stats'),
  progress: (id) => api.get(`/problems/${id}/progress`),
  feedbackState: (id) => api.get(`/problems/${id}/feedback`),
  feedback: (id, fixed) => api.post(`/problems/${id}/feedback`, { fixed }),
  setRoute: (id, data) => api.patch(`/problems/${id}/route`, data),
  // Evidence (multipart upload). `transcript` is optional client-side STT text
  // (e.g. from Puter.js); when supplied the backend uses it instead of server STT.
  uploadEvidence: (id, file, type, transcript) => {
    const form = new FormData();
    form.append('file', file);
    form.append('type', type);
    if (transcript) form.append('transcript', transcript);
    return api.post(`/problems/${id}/evidence`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  listEvidence: (id) => api.get(`/problems/${id}/evidence`),
  // AI pipeline
  analyze: (id) => api.post(`/ai/analyze/${id}`),
  // Solutions for a problem (Phase 4 preview)
  solutions: {
    list: (problemId, params = {}) => api.get(`/problems/${problemId}/solutions`, { params }),
    get: (problemId, solutionId) => api.get(`/problems/${problemId}/solutions/${solutionId}`),
    create: (problemId, data) => api.post(`/problems/${problemId}/solutions`, data),
    update: (problemId, solutionId, data) => api.patch(`/problems/${problemId}/solutions/${solutionId}`, data),
  },
};

export const aiApi = {
  analyze: (id) => api.post(`/ai/analyze/${id}`),
  extractTags: (title, description, transcript = '') =>
    api.post('/ai/extract-tags', { title, description, transcript }),
  translate: (text, target_language) => api.post('/ai/translate', { text, target_language }),
};

export const tagsApi = {
  list: () => api.get('/tags'),
};

export const notificationsApi = {
  list: () => api.get('/notifications'),
  markRead: (id) => api.post(`/notifications/${id}/read`),
  markAllRead: () => api.post('/notifications/read-all'),
};

// Phase 4 — Universities / HEI
export const universitiesApi = {
  list: (params = {}) => api.get('/universities', { params }),
  mine: () => api.get('/universities/mine'),
  memberOf: () => api.get('/universities/member-of'),
  create: (data) => api.post('/universities', data),
  get: (id) => api.get(`/universities/${id}`),
  selfLink: (id, data = {}) => api.post(`/universities/${id}/self-link`, data),
  addMember: (id, data) => api.post(`/universities/${id}/members`, data),
  listStudents: (id) => api.get(`/universities/${id}/students`),
  addStudentsBulk: (id, data) => api.post(`/universities/${id}/students/bulk`, data),
  options: () => api.get('/universities/options'),
  registry: (params = {}) => api.get('/universities/registry', { params }),
  checkEmail: (data) => api.post('/universities/registry/check-email', data),
  listFaculty: (id) => api.get(`/universities/${id}/faculty`),
  addFaculty: (id, data) => api.post(`/universities/${id}/faculty`, data),
  removeFaculty: (id, userId) => api.delete(`/universities/${id}/faculty/${userId}`),
  addStudent: (id, data) => api.post(`/universities/${id}/students`, data),
  registryMeta: () => api.get('/universities/registry/meta'),
  registryDistricts: (state) => api.get('/universities/registry/districts', { params: { state } }),
  switchFaculty: (id, userId, active) => api.patch(`/universities/${id}/faculty/${userId}`, { active }),
  resetFacultyPassword: (id, userId) => api.post(`/universities/${id}/faculty/${userId}/reset-password`),
  transferStudents: (id, userId, toUserId) => api.post(`/universities/${id}/faculty/${userId}/transfer-students`, { to_user_id: toUserId }),
  switchStudent: (id, userId, active) => api.patch(`/universities/${id}/students/${userId}`, { active }),
  resetStudentPassword: (id, userId) => api.post(`/universities/${id}/students/${userId}/reset-password`),
  profile: (id) => api.get(`/universities/${id}/profile`),
  saveProfile: (id, data) => api.put(`/universities/${id}/profile`, data),
  saveExpertise: (id, expertise) => api.put(`/universities/${id}/my-expertise`, { expertise }),
  pendingReviews: () => api.get('/universities/review/pending'),
  review: (id, data) => api.post(`/universities/${id}/review`, data),
  suggest: (data) => api.post('/universities/suggest', data),
};

// Phase 4 — Teams
export const teamsApi = {
  create: (data) => api.post('/teams', data),
  list: () => api.get('/teams'),
  get: (id) => api.get(`/teams/${id}`),
  addMember: (id, data) => api.post(`/teams/${id}/members`, data),
};

// Phase 4 — Collaboration search (find students/faculty to invite)
export const usersApi = {
  search: (q) => api.get('/users/search', { params: { q } }),
};

// Phase 4 — Proposals (solutions)
export const proposalsApi = {
  create: (data) => api.post('/proposals', data),
  list: (params = {}) => api.get('/proposals', { params }),
  get: (id) => api.get(`/proposals/${id}`),
  update: (id, data) => api.patch(`/proposals/${id}`, data),
  submit: (id) => api.post(`/proposals/${id}/submit`),
  approve: (id) => api.post(`/proposals/${id}/approve`),
  forward: (id, data) => api.post(`/proposals/${id}/forward`, data),
};

// Phase 5 — Industries
export const industriesApi = {
  list: () => api.get('/industries'),
  domains: () => api.get('/industries/domains'),
  mine: () => api.get('/industries/mine'),
  create: (data) => api.post('/industries', data),
  get: (id) => api.get(`/industries/${id}`),
  update: (id, data) => api.patch(`/industries/${id}`, data),
  proposals: (id) => api.get(`/industries/${id}/proposals`),
};

// Phase 5 — Collaborations
export const collaborationsApi = {
  create: (data) => api.post('/collaborations', data),
  list: () => api.get('/collaborations'),
  get: (id) => api.get(`/collaborations/${id}`),
  update: (id, data) => api.patch(`/collaborations/${id}`, data),
  addMilestone: (id, data) => api.post(`/collaborations/${id}/milestones`, data),
  updateMilestone: (id, mid, data) => api.patch(`/collaborations/${id}/milestones/${mid}`, data),
  addDeliverable: (id, data) => api.post(`/collaborations/${id}/deliverables`, data),
  addIp: (id, data) => api.post(`/collaborations/${id}/ip`, data),
  uploadIpDocument: (id, file, type, status, referenceNo) => {
    const form = new FormData();
    form.append('file', file);
    form.append('type', type);
    form.append('status', status);
    if (referenceNo) form.append('reference_no', referenceNo);
    return api.post(`/collaborations/${id}/ip/upload`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  addImpact: (id, data) => api.post(`/collaborations/${id}/impact`, data),
};

// Phase 6 — Government analytics
export const governmentApi = {
  analytics: () => api.get('/government/analytics'),
  leaderboards: () => api.get('/government/leaderboards'),
  impactReports: () => api.get('/government/impact-reports'),
};

// Officer portal: complaints inside the officer's own office tree
export const officerApi = {
  me: () => api.get('/officer/me'),
  dashboard: () => api.get('/officer/dashboard'),
  analytics: () => api.get('/officer/analytics'),
  staffOptions: (id) => api.get(`/officer/grievances/${id}/staff-options`),
  assignStaff: (id, body) => api.post(`/officer/grievances/${id}/assign-staff`, body),
  teamSummary: () => api.get('/officer/team/summary'),
  teamOffices: (params) => api.get('/officer/team/offices', { params }),
  teamOfficers: (params) => api.get('/officer/team/officers', { params }),
  createOfficer: (body) => api.post('/officer/team/officers', body),
  updateOfficer: (id, body) => api.patch(`/officer/team/officers/${id}`, body),
  resetOfficerPassword: (id) => api.post(`/officer/team/officers/${id}/reset-password`),
  employeeTypes: () => api.get('/officer/employee-types'),
  employees: (params) => api.get('/officer/employees', { params }),
  createEmployee: (body) => api.post('/officer/employees', body),
  updateEmployee: (id, body) => api.patch(`/officer/employees/${id}`, body),
  list: (params) => api.get('/officer/grievances', { params }),
  get: (id) => api.get(`/officer/grievances/${id}`),
  forwardOptions: (id) => api.get(`/officer/grievances/${id}/forward-options`),
  act: (id, action, body = {}) => api.post(`/officer/grievances/${id}/${action}`, body),
};

// Phase 7 — Admin
// Engagement — comments + upvotes
export const engagementApi = {
  addComment: (data) => api.post('/engagement/comments', data),
  listComments: (entity_type, entity_id) => api.get('/engagement/comments', { params: { entity_type, entity_id } }),
  toggleUpvote: (problem_id) => api.post('/engagement/upvotes', { problem_id }),
  upvoteCount: (problem_id) => api.get('/engagement/upvotes', { params: { problem_id } }),
};

export default api;
export const insightsApi = {
  platform: () => api.get('/insights/platform'),
  ai: () => api.get('/insights/ai'),
};
