import { create } from 'zustand';
import api, { errorMessage } from '../api';

// Object storage answers a rejected upload with S3 XML; show what it means, never the XML (it names the bucket).
const STORAGE_ERRORS = {
  EntityTooLarge: 'The file is larger than 50 MB.',
  EntityTooSmall: 'The file is empty.',
  AccessDenied: 'The upload link was refused or has expired. Start the upload again.',
  RequestExpired: 'The upload link expired. Start the upload again.',
  ExpiredToken: 'The upload link expired. Start the upload again.',
  SignatureDoesNotMatch: 'The upload link was refused. Start the upload again.',
};
function storageUploadError(status, body) {
  const code = /<Code>([^<]+)<\/Code>/.exec(body || '')?.[1];
  if (code && STORAGE_ERRORS[code]) return STORAGE_ERRORS[code];
  if (status >= 500) return 'File storage is unavailable right now. Try again in a moment.';
  return 'The dataset upload was rejected. Check the file and try again.';
}

const emptyProject = {
  id: '', name: '', targetVariable: '', problemType: '', status: '', description: '',
  bestModel: 'None', bestF1: null, bestAccuracy: null, bestMse: null,
  rowsCount: 0, columnsCount: 0, missingValuesPct: 0, balancingMethod: 'None',
  modelsTestedCount: 0, topFeatures: [], features: [], featureEngineeringDecisions: [],
  timeline: [], hpoTrials: [], shapGlobal: [], shapLocal: { probability: 0, drivers: [] },
  distributions: {}, correlations: { columns: [], values: [] }, classDistribution: [],
  structure: { numerical: 0, categorical: 0, datetime: 0, text: 0 }, qualityHealth: {},
  monitoring: { driftPsi: null, driftStatus: 'No monitoring dataset', driftAlerts: [] },
};
function mapProject(project, card = {}, eda = project.eda_profile_json || {}) {
  return {
    ...emptyProject, id: project.id, name: project.name, targetVariable: project.target_variable,
    problemType: project.problem_type, status: project.status, description: project.description,
    bestModel: card.best_model ?? 'None', bestF1: card.best_f1 ?? null,
    bestAccuracy: card.best_accuracy ?? null, bestMse: card.best_mse ?? null,
    rowsCount: eda.rows_count ?? card.rows_count ?? 0, columnsCount: eda.columns_count ?? card.columns_count ?? 0,
    missingValuesPct: Number((eda.missing_pct ?? card.missing_values_pct ?? 0).toFixed(2)),
    balancingMethod: card.balancing_method ?? 'None', modelsTestedCount: card.models_tested_count ?? 0,
    topFeatures: card.top_features ?? [], modelPath: card.model_path,
    modelsComparison: card.models_comparison_json ?? {}, shapGlobal: card.shap_global_json ?? [],
    shapLocal: card.shap_local_json ?? emptyProject.shapLocal, edaAnalysis: project.eda_analysis,
    qualityHealth: eda.quality_health ?? {}, features: eda.features ?? [],
    classDistribution: eda.class_distribution ?? [], correlations: eda.correlations ?? emptyProject.correlations,
    distributions: eda.distributions ?? {},
    structure: { numerical: eda.numerical_count ?? 0, categorical: eda.categorical_count ?? 0, datetime: eda.datetime_count ?? 0, text: eda.text_count ?? 0 },
  };
}
export const useProjectStore = create((set, get) => ({
  projects: [], activeProjectId: localStorage.getItem('aidso-active-project') || '',
  projectJobs: {}, chatHistories: {}, error: '', loading: false, authReady: false,
  currentUser: (() => { try { return JSON.parse(localStorage.getItem('aidso-user') || 'null'); } catch { return null; } })(),
  connections: {},
  initializeAuth: async () => {
    try {
      const { data } = await api.get('/auth/me');
      if (!data.user) {
        localStorage.removeItem('aidso-user');
        set({ currentUser: null, projects: [], activeProjectId: '' });
      } else set(state => ({ currentUser: { ...state.currentUser, ...data.user } }));
    } catch (err) { set({ error: errorMessage(err) }); }
    finally { set({ authReady: true }); }
  },
  getActiveProject: () => get().projects.find(p => p.id === get().activeProjectId) || emptyProject,
  clearError: () => set({ error: '' }),
  setActiveProjectId: (id) => {
    localStorage.setItem('aidso-active-project', id);
    set({ activeProjectId: id });
    get().fetchProjectDetails(id).catch(() => {});
    get().fetchProjectJobs(id);
  },
  addChatMessage: (id, message) => set(state => ({ chatHistories: { ...state.chatHistories, [id]: [...(state.chatHistories[id] || []), message] } })),
  updateChatMessage: (id, index, update) => set(state => ({ chatHistories: { ...state.chatHistories, [id]: (state.chatHistories[id] || []).map((message, i) => i === index ? update(message) : message) } })),
  clearChatHistory: (id) => set(state => ({ chatHistories: { ...state.chatHistories, [id]: [] } })),
  fetchProjectJobs: async (id) => {
    if (!id) return;
    try {
      const { data } = await api.get(`/projects/${id}/jobs`);
      set(state => ({ projectJobs: { ...state.projectJobs, [id]: data.jobs } }));
      return data.jobs;
    } catch (err) { set({ error: errorMessage(err) }); }
  },
  login: async (identity, password) => {
    try {
      const { data } = await api.post('/auth/login', { identity, password });
      const user = { ...data.user, refreshToken: data.refreshToken };
      localStorage.setItem('aidso-user', JSON.stringify(user));
      set({ currentUser: user, projects: [], activeProjectId: '', error: '' });
      return { success: true };
    } catch (err) { return { success: false, error: errorMessage(err) }; }
  },
  updateProfile: async ({ fullName, email, password }) => {
    try {
      const { data } = await api.put('/auth/profile', { full_name: fullName, email, password: password || undefined });
      const updatedUser = { ...get().currentUser, ...data.user };
      localStorage.setItem('aidso-user', JSON.stringify(updatedUser));
      set({ currentUser: updatedUser, error: '' });
      return { success: true, user: data.user };
    } catch (err) { return { success: false, error: errorMessage(err) }; }
  },
  signup: async (fullName, username, email, password) => {
    try {
      const { data } = await api.post('/auth/signup', { full_name: fullName, username, email, password });
      const user = { ...data.user, refreshToken: data.refreshToken };
      localStorage.setItem('aidso-user', JSON.stringify(user));
      set({ currentUser: user, projects: [], activeProjectId: '', error: '' });
      return { success: true };
    } catch (err) { return { success: false, error: errorMessage(err) }; }
  },
  logout: async () => {
    try { await api.post('/auth/logout', { refresh_token: get().currentUser?.refreshToken }); }
    finally {
      localStorage.removeItem('aidso-user'); localStorage.removeItem('aidso-active-project');
      set({ currentUser: null, projects: [], activeProjectId: '', projectJobs: {}, chatHistories: {}, error: '' });
    }
  },
  forgotPassword: async (email) => {
    try { const { data } = await api.post('/auth/forgot-password', { email }); return { success: true, message: data.message }; }
    catch (err) { return { success: false, error: errorMessage(err) }; }
  },
  updateConnections: (connections) => set({ connections }),
  fetchProjects: async () => {
    const user = get().currentUser;
    if (!user) return;
    set({ loading: true });
    try {
      const { data } = await api.get('/projects');
      if (get().currentUser?.username !== user.username) return;
      const projects = data.map(p => ({ ...mapProject(p), ...get().projects.find(old => old.id === p.id), status: p.status }));
      const id = projects.some(p => p.id === get().activeProjectId) ? get().activeProjectId : projects[0]?.id || '';
      localStorage.setItem('aidso-active-project', id);
      set({ projects, activeProjectId: id, error: '' });
      await Promise.all(projects.map(p => get().fetchProjectDetails(p.id)));
    } catch (err) { set({ error: errorMessage(err) }); }
    finally { set({ loading: false }); }
  },
  fetchProjectDetails: async (id) => {
    if (!id) return;
    try {
      const { data } = await api.get(`/projects/${id}`);
      const mapped = mapProject(data.project, data.knowledge_card || {}, data.cached_eda || data.project.eda_profile_json || {});
      mapped.timeline = (data.timeline || []).map(t => ({ time: new Date(t.timestamp.endsWith('Z') ? t.timestamp : t.timestamp + 'Z').toLocaleString(), title: t.title, desc: t.description, type: t.event_type }));
      mapped.featureEngineeringDecisions = (data.decisions || []).map(d => ({ feature: d.feature_name, decision: d.decision, reason: d.reason, confidence: d.confidence, overrideActive: d.override_active, userChoice: d.user_choice, comparisonMetrics: d.comparison_metrics_json }));
      mapped.hpoTrials = data.hpo_trials || [];
      set(state => ({ projects: state.projects.some(p => p.id === id) ? state.projects.map(p => p.id === id ? mapped : p) : state.projects }));
      return mapped;
    } catch (err) { set({ error: errorMessage(err) }); throw err; }
  },
  // Creates the project; once the upload passes quarantine and validation the backend starts an agent run for the goal.
  // onStage(index) follows the server's real progress: 0 upload, 1 validation, 2 profiling, 3 agent.
  createProject: async (name, targetVariable, goal, file, problemType = 'auto', onStage = () => {}) => {
    set({ error: '' });
    const form = new FormData();
    form.append('name', name.trim()); form.append('target_variable', targetVariable.trim());
    form.append('goal', goal.trim()); form.append('problem_type', problemType);
    try {
      if (!file || !file.name.toLowerCase().endsWith('.csv') || file.size === 0 || file.size > 50 * 1024 * 1024) {
        throw new Error('Choose a non-empty CSV file up to 50MB.');
      }
      const { data: upload } = await api.post('/projects/presigned-upload-url', { filename: file.name });
      const uploadForm = new FormData();
      Object.entries(upload.fields || {}).forEach(([key, value]) => uploadForm.append(key, value));
      uploadForm.append('file', file);
      if (upload.url.startsWith('/api/')) {
        await api.post(upload.url.slice(4), uploadForm);
      } else {
        const response = await fetch(upload.url, { method: 'POST', body: uploadForm }).catch(() => null);
        if (!response) throw new Error('File storage could not be reached. Check your connection and try again.');
        if (!response.ok) throw new Error(storageUploadError(response.status, await response.text().catch(() => '')));
      }
      form.append('dataset_path', upload.s3_path);
      onStage(1);
      // Validation runs in a sandbox pod and can outlast a gateway timeout, so the server answers 202 and we poll.
      const { data: started } = await api.post('/projects', form, { headers: { Prefer: 'respond-async' } });
      const STAGE_INDEX = { validating: 1, profiling: 2, saving: 2, agent: 3 };
      let creation = started;
      for (let wait = 800; creation.status === 'queued' || creation.status === 'running'; wait = Math.min(wait * 1.25, 3000)) {
        if (creation.stage in STAGE_INDEX) onStage(STAGE_INDEX[creation.stage]);
        await new Promise(resolve => setTimeout(resolve, wait));
        ({ data: creation } = await api.get(`/projects/creations/${started.id}`));
      }
      if (creation.status === 'failed') {
        throw new Error(creation.error || 'The project could not be created. Try again.');
      }
      onStage(3);
      const { data: details } = await api.get(`/projects/${creation.project_id}`);
      const data = { project: details.project, agent_run: creation.agent_run };
      const project = mapProject(data.project);
      localStorage.setItem('aidso-active-project', project.id);
      set(state => ({ projects: [...state.projects, project], activeProjectId: project.id, error: '' }));
      await get().fetchProjectDetails(project.id);
      return { id: project.id, agentRun: data.agent_run };
    } catch (err) { set({ error: errorMessage(err) }); throw err; }
  },
  applyOverride: async (id, feature, choice) => get().applyFeatureTransformation(id, feature, choice),
  applyFeatureTransformation: async (id, feature, transformation) => {
    const { data } = await api.post(`/projects/${id}/transform`, { feature_name: feature, transformation });
    await get().fetchProjectDetails(id);
    return data;
  },
  triggerTraining: async (id, method = 'Median', models = null) => {
    try {
      // models=null trains the task's whole family; a list trains only those models.
      await api.post(`/projects/${id}/train`, null, {
        params: { imputation_method: method, ...(models?.length ? { models } : {}) },
        paramsSerializer: { indexes: null },
      });
      await get().fetchProjectDetails(id);
      await get().fetchProjectJobs(id);
    } catch (err) { set({ error: errorMessage(err) }); throw err; }
  },
}));
