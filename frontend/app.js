// =========================================================================
    // VEDA AI — Desktop Assistant & FastAPI GUI Controller
    // =========================================================================

    const state = {
      activeConvId: null,
      editingMessageId: null,
      activeWorkspaceId: null,
      addFileTargetWsId: null,
      temporaryMode: false,
      thinkMode: false,
      theme: 'dark',
      speechLanguage: 'auto',
      autoReadResponses: false,
      topP: 0.9,
      systemPrompt: '',
      providerMode: 'local',
      activeModel: 'No model',
      cloudProvider: 'Google Gemini',
      cloudModelId: 'gemini-2.5-flash',
      tokPerSec: 28.5,
      ttftMs: 142,
      attachment: null,
      qwenLoaded: true,
      voiceListening: false,
      searchQuery: '',
      chatViewRevision: 0,
      isSending: false,
      temporaryMessages: [],
      runtime: { state: 'stopped', ready: false },
      runtimePollHandle: null,
      runtimePollAttempts: 0,
      voiceRecorder: null,
      voiceStream: null,
      voiceChunks: []
    };

    let workspaces = [];
    let recentChats = [];
    const conversationsDB = {};
    let models = [];
    let backendConnected = false;

    let toastTimer = null;
    function showToast(message) {
      const banner = document.getElementById('toastBanner');
      const text = document.getElementById('toastText');
      if (!banner || !text) return;
      text.textContent = message;
      banner.classList.remove('opacity-0');
      banner.classList.add('opacity-100');
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => {
        banner.classList.remove('opacity-100');
        banner.classList.add('opacity-0');
      }, 2400);
    }

    function setAppTheme(themeName, notifyUser = true) {
      themeName = themeName === 'light' ? 'light' : 'dark';
      state.theme = themeName;
      document.body.classList.remove('theme-light');
      const labels = {
        dark: 'Dark',
        light: 'Light'
      };
      if (themeName !== 'dark') {
        document.body.classList.add(`theme-${themeName}`);
      }
      const badge = document.getElementById('activeThemeBadge');
      if (badge) badge.textContent = labels[themeName] || 'Midnight Dark';

      document.querySelectorAll('.theme-choice-btn').forEach(btn => {
        btn.classList.remove('border-2', 'border-[#8B5CF6]', 'bg-[#8B5CF6]/15');
        btn.classList.add('border', 'border-[#2C2C33]', 'bg-[#18181D]');
      });
      const activeBtn = document.getElementById(`themeBtn-${themeName}`);
      if (activeBtn) {
        activeBtn.classList.remove('border', 'border-[#2C2C33]', 'bg-[#18181D]');
        activeBtn.classList.add('border-2', 'border-[#8B5CF6]', 'bg-[#8B5CF6]/15');
      }
      saveLocalPreferences();
      if (notifyUser) showToast(`Theme switched to ${labels[themeName] || themeName}`);
    }

    async function initApp() {
      bindUIActions();
      initFloatingSettingsDrag();
      loadLocalPreferences();
      const composerInput = document.getElementById('composerInput');
      if (composerInput) composerInput.addEventListener('keydown', handleComposerKeydown);
      try {
        const bootstrap = await apiRequest('/api/bootstrap');
        applyBootstrap(bootstrap);
        backendConnected = true;
      } catch (error) {
        backendConnected = false;
        showToast(`Backend unavailable: ${error.message}`);
      }
      renderWorkspacesTree();
      renderHistorySidebar();
      updateStorageSummary();
      updateRuntimeUI();
    }

    function saveLocalPreferences() {
      const temperature = document.getElementById('temperatureSlider');
      const topP = document.getElementById('topPSlider');
      const prompt = document.getElementById('systemPromptInput');
      state.topP = Number(topP?.value || state.topP || 0.9);
      if (prompt) state.systemPrompt = prompt.value.trim();
      try {
        localStorage.setItem('veda.preferences', JSON.stringify({
          theme: state.theme,
          thinkMode: state.thinkMode,
          temperature: Number(temperature?.value || 0.6),
          topP: state.topP,
          systemPrompt: prompt?.value ?? state.systemPrompt,
          speechLanguage: state.speechLanguage,
          autoReadResponses: state.autoReadResponses
        }));
      } catch (error) {
        console.warn('Could not save VEDA preferences:', error);
      }
    }

    function loadLocalPreferences() {
      let preferences = {};
      try {
        preferences = JSON.parse(localStorage.getItem('veda.preferences') || '{}');
      } catch (error) {
        console.warn('Could not read VEDA preferences:', error);
      }
      const prompt = document.getElementById('systemPromptInput');
      const temperature = document.getElementById('temperatureSlider');
      const topP = document.getElementById('topPSlider');
      const speechLanguage = document.getElementById('settingSpeechLanguage');
      const autoReadCheckbox = document.getElementById('settingAutoReadResponses');
      const oldDefaultPrompt = 'You are VEDA AI, a private local engineering assistant. Give accurate, practical answers and cite workspace files when RAG provides them.';
      const updatedDefaultPrompt = "You are VEDA AI, a private local assistant. Answer the user's request directly, accurately, and concisely. Use practical steps when useful. Use Markdown and language-labeled code blocks when useful. Never invent files or paths, list files unless asked, or append a generic invitation. For greetings, give a brief greeting; for identity questions, answer in one short sentence.";
      if (prompt && typeof preferences.systemPrompt === 'string') {
        prompt.value = preferences.systemPrompt === oldDefaultPrompt ? updatedDefaultPrompt : preferences.systemPrompt;
      }
      if (temperature && Number.isFinite(Number(preferences.temperature))) temperature.value = String(preferences.temperature);
      if (topP && Number.isFinite(Number(preferences.topP))) topP.value = String(preferences.topP);
      state.systemPrompt = prompt?.value.trim() || '';
      state.topP = Number(topP?.value || 0.9);
      state.speechLanguage = ['auto', 'en', 'hi', 'mr'].includes(preferences.speechLanguage) ? preferences.speechLanguage : 'auto';
      if (speechLanguage) speechLanguage.value = state.speechLanguage;
      state.autoReadResponses = Boolean(preferences.autoReadResponses);
      if (autoReadCheckbox) autoReadCheckbox.checked = state.autoReadResponses;
      setThinkMode(typeof preferences.thinkMode === 'boolean' ? preferences.thinkMode : false);
      setTextFromInput('tempValDisplay', temperature?.value || '0.6');
      setTextFromInput('topPValDisplay', topP?.value || '0.9');
      if (preferences.theme === 'dark' || preferences.theme === 'light') {
        setAppTheme(preferences.theme, false);
      }
    }

    async function apiRequest(path, options = {}) {
      const headers = new Headers(options.headers || {});
      if (options.body && !(options.body instanceof FormData)) headers.set('Content-Type', 'application/json');
      const response = await fetch(path, { ...options, headers });
      const contentType = response.headers.get('content-type') || '';
      const responseText = response.status === 204 || response.status === 205 ? '' : await response.text();
      let payload = null;
      if (responseText.trim() && contentType.includes('application/json')) {
        try {
          payload = JSON.parse(responseText);
        } catch (error) {
          if (response.ok) throw new Error('Server returned invalid JSON');
          payload = { detail: responseText };
        }
      }
      if (!response.ok) throw new Error(payload?.detail || responseText || `Request failed (${response.status})`);
      return payload;
    }

    function conversationGroup(dateText) {
      const date = new Date(dateText || Date.now());
      if (Number.isNaN(date.getTime())) return 'Previous 7 Days';
      const today = new Date();
      const startToday = new Date(today.getFullYear(), today.getMonth(), today.getDate());
      const day = new Date(date.getFullYear(), date.getMonth(), date.getDate());
      const daysAgo = Math.floor((startToday - day) / 86400000);
      if (daysAgo <= 0) return 'Today';
      if (daysAgo === 1) return 'Yesterday';
      if (daysAgo <= 7) return 'Previous 7 Days';
      return 'Older';
    }

    function applyBootstrap(data) {
      workspaces = (data.workspaces || []).map(workspace => ({
        expanded: true,
        filesExpanded: true,
        chatsExpanded: true,
        ...workspace
      }));
      Object.keys(conversationsDB).forEach(id => delete conversationsDB[id]);
      const conversations = data.conversations || [];
      conversations.forEach(conversation => {
        const messagesLoaded = Array.isArray(conversation.messages);
        conversation.messages = (conversation.messages || []).map(message => ({
          ...message,
          intro: message.intro || message.text || '',
          persisted: true
        }));
        conversation.messagesLoaded = messagesLoaded;
        conversationsDB[conversation.id] = conversation;
      });
      recentChats = conversations
        .filter(conversation => !conversation.workspaceId)
        .map(conversation => ({
          id: conversation.id,
          title: conversation.title,
          group: conversationGroup(conversation.updated_at || conversation.created_at)
        }));
      models = data.models || [];
      state.modelDirectory = data.models_dir || '';
      state.runtime = data.runtime || { state: 'stopped', ready: false };
      const runningModel = models.find(model => state.runtime.model && model.path.toLowerCase() === state.runtime.model.toLowerCase());
      state.activeModel = runningModel?.name || (state.runtime.model ? modelDisplayName(state.runtime.model) : 'No model');
      state.audio = data.audio || {};
      renderModelLists();
      if (state.runtime.state === 'starting') refreshRuntimeStatus();
    }

    function renderModelLists() {
      const dropdown = document.getElementById('modelDropdownList');
      const library = document.getElementById('modelLibraryList');
      const emptyState = '<div class="px-3 py-3 text-[12px] text-[#8E8E98]">No GGUF models yet. Use Settings → Models → Browse to add one from this PC.</div>';
      if (dropdown) {
        dropdown.innerHTML = models.length ? models.map(model => `
          <button ${actionAttrs('startModel', [model.path])} aria-pressed="${isModelSelected(model)}" class="w-full px-2.5 py-2 rounded-xl ${isModelSelected(model) ? 'bg-[#302744] text-white' : 'hover:bg-[#282830] text-white'} flex items-center justify-between gap-3 text-left cursor-pointer">
            <span class="truncate">${escapeHtml(model.name)}</span>
            <span class="font-mono text-[10px] text-[#9A9AA2] shrink-0">${isModelSelected(model) ? 'Selected' : escapeHtml(model.size)}</span>
          </button>
        `).join('') : emptyState;
      }
      if (library) {
        library.innerHTML = models.length ? models.map(model => `
          <div class="p-3 rounded-2xl bg-[#131316] border border-[#28282F] flex items-center justify-between gap-3">
            <div class="min-w-0">
              <div class="text-[13px] font-semibold text-white truncate">${escapeHtml(model.name)}</div>
              <div class="text-[11px] text-[#8E8E98] font-mono">${escapeHtml(model.size)}</div>
            </div>
            <button ${actionAttrs('startModel', [model.path])} class="px-3 py-1.5 rounded-xl bg-[#24242A] hover:bg-[#303038] text-[12px] text-white shrink-0 cursor-pointer">Load</button>
          </div>
        `).join('') : `<div class="p-4 rounded-2xl bg-[#131316] border border-[#28282F] text-[12.5px] text-[#9A9AA2]">${emptyState}</div>`;
      }
    }

    function updateRuntimeUI() {
      const runtime = state.runtime || { state: 'stopped', ready: false };
      const statusText = document.getElementById('fastApiStatusText');
      const statusPill = document.getElementById('fastApiStatusPill');
      const providerText = document.getElementById('providerStatusText');
      const providerPill = document.getElementById('providerStatusPill');
      const runtimeBadge = document.getElementById('modelRuntimeBadge');
      const runtimeButton = document.getElementById('loadModelBtn');
      const stateLabel = runtime.ready ? 'Ready' : runtime.state === 'starting' ? 'Starting' : 'Stopped';
      const modelName = runtime.model
        ? (models.find(model => model.path.toLowerCase() === runtime.model.toLowerCase())?.name || modelDisplayName(runtime.model))
        : (state.activeModel && state.activeModel !== 'No model' ? state.activeModel : 'No model');

      if (statusText) statusText.textContent = backendConnected ? 'VEDA API is running at 127.0.0.1:8000' : 'VEDA API is unavailable';
      if (statusPill) {
        statusPill.textContent = backendConnected ? 'Connected' : 'Offline';
        statusPill.className = `px-2.5 py-1 rounded-full text-[11px] font-mono ${backendConnected ? 'bg-[#10B981]/15 text-[#10B981]' : 'bg-red-500/15 text-red-300'}`;
      }
      const reportedProvider = String(runtime.provider || runtime.provider_mode || runtime.backend || '').toLowerCase();
      const onlineReady = Boolean(runtime.online_ready || runtime.cloud_ready || runtime.remote_ready ||
        ((reportedProvider.includes('online') || reportedProvider.includes('cloud') || reportedProvider.includes('remote')) && runtime.ready));
      const modelReady = Boolean(runtime.ready || onlineReady);
      const activeProvider = onlineReady ? 'Online' : modelReady ? 'Local' : 'No model';
      if (providerText) providerText.textContent = activeProvider;
      if (providerPill) {
        providerPill.className = `px-3 py-1 rounded-full border text-[12px] font-medium flex items-center gap-1.5 transition cursor-pointer ${modelReady ? 'bg-[#142620] border-[#10B981]/35 text-[#10B981]' : 'bg-[#351B1D] border-red-500/40 text-red-300'}`;
        providerPill.title = modelReady ? `${activeProvider} model is running` : 'No model is running';
      }
      if (runtimeBadge) runtimeBadge.textContent = modelReady ? `Loaded • ${modelName}` : stateLabel;
      if (runtimeButton) {
        const canStopModel = runtime.ready && runtime.managed_by_veda;
        const externalModel = runtime.ready && !runtime.managed_by_veda;
        runtimeButton.textContent = canStopModel ? 'Stop local model' : runtime.state === 'starting' ? 'Loading model…' : externalModel ? 'Model already ready' : 'Load selected model';
        runtimeButton.disabled = runtime.state === 'starting' || externalModel;
      }
      const visionToggle = document.getElementById('visionToggle');
      const visionStatus = document.getElementById('visionModeStatus');
      if (visionToggle) {
        visionToggle.checked = Boolean(runtime.vision_enabled);
        visionToggle.disabled = runtime.state === 'starting';
      }
      if (visionStatus) {
        visionStatus.textContent = !runtime.vision_enabled
          ? runtime.vision_available
            ? `Off · ${String(runtime.available_mmproj || '').split(/[\\/]/).pop()} found, stays unloaded`
            : 'Off · projector stays unloaded'
          : runtime.vision_ready
            ? `On · projector loaded (${String(runtime.mmproj || '').split(/[\\/]/).pop()})`
            : runtime.ready && !runtime.managed_by_veda
              ? 'Preference saved · external server is unchanged'
              : 'On · projector loads when VEDA starts the model';
      }
      const modelNameEl = document.getElementById('metricModelName');
      const modelPathEl = document.getElementById('metricModelPath');
      const modelStatusEl = document.getElementById('metricTtftVal');
      const backendEl = document.getElementById('metricBackend');
      const whisperEl = document.getElementById('whisperStatus');
      const whisperMetricEl = document.getElementById('metricWhisper');
      const piperMetricEl = document.getElementById('metricPiper');
      const modelDirEl = document.getElementById('modelDirectoryLabel');
      if (modelNameEl) modelNameEl.textContent = modelName;
      const composerModel = document.getElementById('composerModelLabel');
      if (composerModel) composerModel.textContent = modelName;
      if (modelPathEl) modelPathEl.textContent = runtime.model || '—';
      if (modelStatusEl) modelStatusEl.textContent = stateLabel;
      if (backendEl) backendEl.textContent = backendConnected ? '127.0.0.1:8000' : 'Offline';
      if (whisperEl) whisperEl.textContent = state.audio?.whisper?.ready ? 'Whisper ready' : 'Whisper not configured';
      if (whisperMetricEl) whisperMetricEl.textContent = state.audio?.whisper?.ready ? 'Ready' : 'Not configured';
      if (piperMetricEl) piperMetricEl.textContent = state.audio?.piper?.ready ? 'Ready' : 'Not configured';
      if (modelDirEl && state.modelDirectory) modelDirEl.textContent = state.modelDirectory;
    }

    function modelDisplayName(pathOrName) {
      const name = String(pathOrName || '').split(/[\\/]/).pop() || '';
      return name.replace(/\.gguf$/i, '') || 'No model';
    }

    function isModelSelected(model) {
      if (state.runtime?.model && model.path.toLowerCase() === state.runtime.model.toLowerCase()) return true;
      return state.activeModel === model.name;
    }

    async function refreshRuntimeStatus() {
      try {
        const result = await apiRequest('/api/models');
        models = result.models || [];
        state.runtime = result.runtime || state.runtime;
        renderModelLists();
        updateRuntimeUI();
        if (state.runtime.state === 'starting' && state.runtimePollAttempts < 150) {
          state.runtimePollAttempts += 1;
          state.runtimePollHandle = setTimeout(refreshRuntimeStatus, 1200);
        } else {
          state.runtimePollAttempts = 0;
        }
      } catch (error) {
        showToast(`Could not refresh model status: ${error.message}`);
      }
    }

    async function startModel(modelPath) {
      if (state.runtime?.state === 'starting') return;
      const selectedModel = models.find(model => model.path.toLowerCase() === String(modelPath || '').toLowerCase());
      if (state.runtime?.ready && !state.runtime.managed_by_veda) {
        showToast('A local model server is already ready');
        return;
      }
      if (!backendConnected) {
        showToast('Start VEDA with start.bat before loading a model');
        return;
      }
      const selectedPath = modelPath || document.getElementById('ggufPathInput')?.value.trim();
      if (!selectedPath) {
        showToast('Choose a GGUF model from the models folder first');
        return;
      }
      try {
        if (state.runtimePollHandle) clearTimeout(state.runtimePollHandle);
        if (state.runtime?.ready && state.runtime.managed_by_veda) {
          if (state.runtime.model?.toLowerCase() === String(selectedPath).toLowerCase()) {
            state.activeModel = selectedModel?.name || modelDisplayName(selectedPath);
            updateRuntimeUI();
            closeMenus();
            return;
          }
          state.runtime = await apiRequest('/api/runtime/stop', { method: 'POST' });
        }
        state.activeModel = selectedModel?.name || modelDisplayName(selectedPath);
        state.runtime = await apiRequest('/api/runtime/start', {
          method: 'POST',
          body: JSON.stringify({ model_path: selectedPath, context_size: 4096, vision_enabled: Boolean(document.getElementById('visionToggle')?.checked) })
        });
        state.providerMode = 'local';
        const composerModel = document.getElementById('composerModelLabel');
        if (composerModel) composerModel.textContent = state.activeModel;
        const input = document.getElementById('ggufPathInput');
        if (input) input.value = selectedPath;
        state.runtimePollAttempts = 0;
        updateRuntimeUI();
        showToast('Starting local llama.cpp model…');
        refreshRuntimeStatus();
      } catch (error) {
        showToast(`Could not start model: ${error.message}`);
        refreshRuntimeStatus();
      }
    }

    async function handleVisionToggle(enabled) {
      const toggle = document.getElementById('visionToggle');
      if (toggle) toggle.disabled = true;
      try {
        state.runtime = await apiRequest('/api/runtime/vision', {
          method: 'POST',
          body: JSON.stringify({ vision_enabled: Boolean(enabled) })
        });
        updateRuntimeUI();
        if (state.runtime.state === 'starting') {
          showToast(enabled ? 'Loading the vision projector…' : 'Restarting without the vision projector…');
          state.runtimePollAttempts = 0;
          refreshRuntimeStatus();
        } else if (state.runtime.ready && !state.runtime.managed_by_veda) {
          showToast('Vision preference saved; the external model server was not changed');
        } else {
          showToast(enabled ? 'Vision enabled for the next VEDA model start' : 'Vision disabled; projector will stay unloaded');
        }
      } catch (error) {
        updateRuntimeUI();
        showToast(`Could not change Vision mode: ${error.message}`);
      } finally {
        if (toggle) toggle.disabled = state.runtime?.state === 'starting';
      }
    }

    async function loadSelectedModel() {
      if (state.runtime?.state === 'starting') return;
      if (state.runtime?.ready && state.runtime.managed_by_veda) {
        try {
          state.runtime = await apiRequest('/api/runtime/stop', { method: 'POST' });
          if (state.runtimePollHandle) clearTimeout(state.runtimePollHandle);
          updateRuntimeUI();
          showToast('Local model stopped');
        } catch (error) {
          showToast(`Could not stop model: ${error.message}`);
        }
        return;
      }
      await startModel();
    }

    function updateStorageSummary() {
      const summaryEl = document.getElementById('storageWsSummary');
      if (!summaryEl) return;
      const totalFiles = workspaces.reduce((sum, ws) => sum + ws.files.length, 0);
      summaryEl.textContent = `${workspaces.length} Workspace${workspaces.length === 1 ? '' : 's'} (${totalFiles} File${totalFiles === 1 ? '' : 's'} listed)`;
      updateRagStorageStatus();
    }

    function updateRagStorageStatus() {
      const status = document.getElementById('storageRagStatus');
      if (!status) return;
      const workspace = workspaces.find(item => item.id === state.activeWorkspaceId);
      const rag = workspace?.rag;
      if (!workspace) {
        status.textContent = 'No workspace selected';
      } else if (rag?.indexed && rag.files_indexed) {
        status.textContent = `${rag.files_indexed} files · ${rag.chunks_indexed} chunks (${workspace.name})`;
      } else {
        status.textContent = rag?.indexed ? `Indexed, no supported files (${workspace.name})` : `Not indexed (${workspace.name})`;
      }
    }

    async function indexWorkspaceRag() {
      const workspace = workspaces.find(item => item.id === state.activeWorkspaceId);
      if (!workspace) {
        showToast('Select a workspace from the chat workspace picker before indexing');
        return;
      }
      const button = document.getElementById('ragIndexBtn');
      if (button) {
        button.disabled = true;
        button.textContent = 'Indexing workspace…';
      }
      try {
        const result = await apiRequest(`/api/rag/index/${encodeURIComponent(workspace.id)}`, { method: 'POST' });
        workspace.rag = {
          workspace_id: result.workspace_id,
          files_indexed: result.files_indexed,
          chunks_indexed: result.chunks_indexed,
          indexed: result.indexed,
          indexed_at: result.indexed_at
        };
        workspace.files = result.files || workspace.files;
        renderWorkspacesTree();
        updateWorkspaceContextBanner();
        updateRagStorageStatus();
        showToast(`Indexed ${result.files_indexed} files into ${result.chunks_indexed} RAG chunks`);
      } catch (error) {
        showToast(`Could not index workspace: ${error.message}`);
      } finally {
        if (button) {
          button.disabled = false;
          button.textContent = 'Index workspace files';
        }
      }
    }

    function toggleSidebar(forceState) {
      const sidebar = document.getElementById('sidebar');
      const backdrop = document.getElementById('mobileBackdrop');
      if (!sidebar) return;

      if (window.innerWidth < 1024) {
        const isClosed = sidebar.classList.contains('-translate-x-full');
        const shouldOpen = typeof forceState === 'boolean' ? forceState : isClosed;
        sidebar.classList.toggle('-translate-x-full', !shouldOpen);
        if (backdrop) backdrop.classList.toggle('hidden', !shouldOpen);
      } else {
        sidebar.classList.toggle('hidden');
      }
    }

    function filterConversations(query) {
      state.searchQuery = (query || '').trim().toLowerCase();
      renderWorkspacesTree();
      renderHistorySidebar();
    }

    function renderWorkspacesTree() {
      const container = document.getElementById('workspacesTreeContainer');
      if (!container) return;

      const q = state.searchQuery;
      container.innerHTML = workspaces.map(ws => {
        const wsChats = ws.chatIds
          .map(id => ({ id, ...conversationsDB[id] }))
          .filter(c => c.title && (!q || c.title.toLowerCase().includes(q) || ws.name.toLowerCase().includes(q)));

        const wsFiles = ws.files.filter(f => !q || f.name.toLowerCase().includes(q) || ws.name.toLowerCase().includes(q));
        if (q && !ws.name.toLowerCase().includes(q) && wsChats.length === 0 && wsFiles.length === 0) return '';

        const isWsActive = state.activeWorkspaceId === ws.id;
        return `
          <div class="rounded-2xl ${isWsActive ? 'bg-[#1D1D23] border border-[#2E2E38]' : 'hover:bg-[#1A1A1F]'} p-1.5 transition">
            <div class="flex items-center justify-between gap-1 px-1.5 py-1 group">
              <button ${actionAttrs('toggleWorkspaceExpand', [ws.id])} class="flex items-center gap-1.5 text-left min-w-0 flex-1 cursor-pointer">
                <svg class="w-3.5 h-3.5 text-[#7C7C85] transition-transform ${ws.expanded ? 'rotate-90' : ''}" fill="none" stroke="currentColor" stroke-width="2.2" viewBox="0 0 24 24">
                  <path d="M9 18l6-6-6-6" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
                <svg class="w-4 h-4 text-[#A78BFA] shrink-0" fill="none" stroke="currentColor" stroke-width="1.9" viewBox="0 0 24 24">
                  <path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2V7z"/>
                </svg>
                <span class="text-[13px] font-semibold text-white truncate">${escapeHtml(ws.name)}</span>
              </button>
              <div class="flex items-center gap-0.5 opacity-80 group-hover:opacity-100">
                <button ${actionAttrs('startWorkspaceChat', [ws.id])} title="New chat in ${escapeHtml(ws.name)}" class="p-1 rounded-lg hover:bg-[#2A2A32] text-[#9A9AA2] hover:text-white cursor-pointer">
                  <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14" stroke-linecap="round"/></svg>
                </button>
                <button ${actionAttrs('openAddFileModal', [ws.id])} title="Choose files to copy into ${escapeHtml(ws.name)} and add to RAG" class="p-1 rounded-lg hover:bg-[#2A2A32] text-[#9A9AA2] hover:text-white cursor-pointer">
                  <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
                </button>
                <button ${actionAttrs('deleteWorkspace', [ws.id])} title="Delete workspace" class="p-1 rounded-lg hover:bg-red-500/20 text-[#7C7C85] hover:text-red-400 cursor-pointer">
                  <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M18 6L6 18M6 6l12 12" stroke-linecap="round"/></svg>
                </button>
              </div>
            </div>

            ${ws.expanded ? `
              <div class="pl-4 mt-1 space-y-1 border-l border-[#282830] ml-3">
                <div>
                  <button ${actionAttrs('toggleWsSubBranch', [ws.id, 'filesExpanded'])} class="w-full px-1.5 py-0.5 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#7C7C85] hover:text-[#D4D4D8] cursor-pointer">
                    <span>Files (${wsFiles.length})</span>
                    <span>${ws.filesExpanded ? '−' : '+'}</span>
                  </button>
                  ${ws.filesExpanded ? `
                    <div class="space-y-0.5 mt-0.5">
                      ${wsFiles.map(f => {
                        return `
                        <div class="px-2 py-1 rounded-lg hover:bg-[#24242B] flex items-center justify-between text-[12px] text-[#C4C4CC] group/file">
                          <button ${actionAttrs('attachWorkspaceFile', [ws.id, `${ws.name}/${f.name} (${f.size})`])} class="flex items-center gap-1.5 truncate text-left flex-1 cursor-pointer">
                            <span class="w-1.5 h-1.5 rounded-full bg-[#10B981] shrink-0"></span>
                            <span class="font-mono truncate">${escapeHtml(f.name)}</span>
                          </button>
                          <button ${actionAttrs('removeFileFromWorkspace', [ws.id, f.id])} title="Delete file" class="opacity-0 group-hover/file:opacity-100 text-[#7C7C85] hover:text-red-400 px-1 cursor-pointer">&times;</button>
                        </div>
                      `;
                      }).join('')}
                    </div>
                  ` : ''}
                </div>

                <div>
                  <button ${actionAttrs('toggleWsSubBranch', [ws.id, 'chatsExpanded'])} class="w-full px-1.5 py-0.5 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#7C7C85] hover:text-[#D4D4D8] cursor-pointer">
                    <span>Chats (${wsChats.length})</span>
                    <span>${ws.chatsExpanded ? '−' : '+'}</span>
                  </button>
                  ${ws.chatsExpanded ? `
                    <div class="space-y-0.5 mt-0.5">
                      ${wsChats.map(c => `
                        <div class="px-2 py-1.5 rounded-xl ${state.activeConvId === c.id ? 'bg-[#282832] text-white' : 'text-[#B4B4BE] hover:bg-[#222229] hover:text-white'} flex items-center justify-between text-[12.5px] group/chat">
                          <button ${actionAttrs('loadConversation', [c.id])} class="truncate text-left flex-1 cursor-pointer">${escapeHtml(c.title)}</button>
                          <button ${actionAttrs('deleteWorkspaceChat', [ws.id, c.id])} title="Delete chat" class="opacity-0 group-hover/chat:opacity-100 text-[#7C7C85] hover:text-red-400 px-1 cursor-pointer">&times;</button>
                        </div>
                      `).join('')}
                    </div>
                  ` : ''}
                </div>
              </div>
            ` : ''}
          </div>
        `;
      }).join('');
      updateStorageSummary();
    }

    function toggleWorkspaceExpand(wsId) {
      const ws = workspaces.find(w => w.id === wsId);
      if (ws) {
        ws.expanded = !ws.expanded;
        renderWorkspacesTree();
      }
    }

    function toggleWsSubBranch(wsId, key) {
      const ws = workspaces.find(w => w.id === wsId);
      if (ws) {
        ws[key] = !ws[key];
        renderWorkspacesTree();
      }
    }

    function startWorkspaceChat(wsId) {
      const ws = workspaces.find(w => w.id === wsId);
      if (!ws) return;
      state.chatViewRevision += 1;
      state.temporaryMessages = [];
      state.activeWorkspaceId = ws.id;
      state.activeConvId = null;
      state.temporaryMode = false;
      syncTemporaryButtonsUI();
      document.getElementById('welcomeView').classList.remove('hidden');
      document.getElementById('messagesList').classList.add('hidden');
      document.getElementById('messagesList').innerHTML = '';
      document.getElementById('sessionBannerPill').textContent = `New chat in ${ws.name}`;
      updateWorkspaceContextBanner();
      renderWorkspacesTree();
      renderHistorySidebar();
      if (window.innerWidth < 1024) toggleSidebar(false);
      document.getElementById('composerInput').focus();
    }

    function updateWorkspaceContextBanner() {
      const bar = document.getElementById('workspaceContextBar');
      const ws = workspaces.find(w => w.id === state.activeWorkspaceId);
      if (!bar) return;
      if (!ws) {
        bar.classList.add('hidden');
        bar.classList.remove('flex');
        return;
      }
      bar.classList.remove('hidden');
      bar.classList.add('flex');
      document.getElementById('activeWsBadgeName').textContent = ws.name;
      document.getElementById('activeWsBadgePath').textContent = `(${ws.path})`;
      document.getElementById('activeWsFilesPills').innerHTML = ws.files.map(f =>
        `<span class="px-2 py-0.5 rounded-md bg-[#23232A] font-mono text-[11px] text-[#A78BFA]">${escapeHtml(f.name)}</span>`
      ).join('');
    }

    function openCreateWorkspaceModal() {
      document.getElementById('newWsNameInput').value = '';
      document.getElementById('newWsPathInput').value = '';
      document.getElementById('newWsFileInput').value = '';
      document.getElementById('createWorkspaceModal').classList.remove('hidden');
      setTimeout(() => document.getElementById('newWsNameInput').focus(), 40);
    }

    async function confirmCreateWorkspace() {
      const name = document.getElementById('newWsNameInput').value.trim();
      const path = document.getElementById('newWsPathInput').value.trim();
      const initFile = document.getElementById('newWsFileInput').value.trim();
      if (!name) {
        showToast('Please enter a workspace name');
        return;
      }
      if (!path) {
        showToast('Browse to an existing local folder first');
        return;
      }
      let newWs;
      try {
        newWs = await apiRequest('/api/workspaces', {
          method: 'POST',
          body: JSON.stringify({ name, path, initial_file: initFile })
        });
      } catch (error) {
        showToast(`Could not create workspace: ${error.message}`);
        return;
      }
      workspaces.unshift(newWs);
      closeModal('createWorkspaceModal');
      startWorkspaceChat(newWs.id);
      showToast(`Workspace "${name}" created`);
    }

    async function browseWorkspaceFolder() {
      const pathInput = document.getElementById('newWsPathInput');
      try {
        const result = await apiRequest('/api/dialog/select-folder', {
          method: 'POST',
          body: JSON.stringify({ current_path: pathInput.value.trim() })
        });
        if (!result.path) return;
        pathInput.value = result.path;
        const nameInput = document.getElementById('newWsNameInput');
        if (!nameInput.value.trim()) {
          nameInput.value = result.path.split(/[\\/]/).filter(Boolean).pop() || '';
        }
      } catch (error) {
        showToast(`Could not browse for a folder: ${error.message}`);
      }
    }

    async function deleteWorkspace(wsId) {
      const ws = workspaces.find(w => w.id === wsId);
      if (!ws) return;
      try {
        await apiRequest(`/api/workspaces/${encodeURIComponent(wsId)}`, { method: 'DELETE' });
      } catch (error) {
        showToast(`Could not remove workspace: ${error.message}`);
        return;
      }
      workspaces = workspaces.filter(w => w.id !== wsId);
      ws.chatIds.forEach(conversationId => {
        const conversation = conversationsDB[conversationId];
        if (!conversation) return;
        conversation.workspaceId = null;
        if (!recentChats.some(chat => chat.id === conversationId)) {
          recentChats.unshift({ id: conversationId, title: conversation.title, group: 'Today' });
        }
      });
      if (state.activeWorkspaceId === wsId) {
        state.activeWorkspaceId = null;
        updateWorkspaceContextBanner();
        if (state.activeConvId && conversationsDB[state.activeConvId]) {
          document.getElementById('sessionBannerPill').textContent = conversationsDB[state.activeConvId].title;
        }
      }
      renderWorkspacesTree();
      renderHistorySidebar();
      showToast('Workspace removed');
    }

    function openAddFileModal(wsId) {
      const ws = workspaces.find(w => w.id === wsId);
      if (!ws) return;
      state.addFileTargetWsId = wsId;
      const input = document.getElementById('workspaceRagFileInput');
      if (input) {
        input.value = '';
        input.click();
      }
    }

    async function handleWorkspaceFileImport(event) {
      const ws = workspaces.find(w => w.id === state.addFileTargetWsId);
      const files = Array.from(event.target.files || []);
      if (!ws || !files.length) return;
      showToast(`Adding ${files.length} file${files.length === 1 ? '' : 's'} to ${ws.name} and indexing for RAG…`);
      try {
        const form = new FormData();
        files.forEach(file => form.append('files', file, file.name));
        const result = await apiRequest(`/api/workspaces/${encodeURIComponent(ws.id)}/import-files`, { method: 'POST', body: form });
        ws.files = result.files || ws.files;
        ws.rag = result.rag || ws.rag;
        ws.filesExpanded = true;
        renderWorkspacesTree();
        updateWorkspaceContextBanner();
        const warning = result.warnings?.length ? ` ${result.warnings.join(' ')}` : '';
        showToast(`Added ${files.length} file${files.length === 1 ? '' : 's'} to ${ws.name} and updated its RAG index.${warning}`);
      } catch (error) {
        showToast(`Could not import files: ${error.message}`);
      } finally {
        event.target.value = '';
      }
    }

    async function removeFileFromWorkspace(wsId, fileId) {
      const ws = workspaces.find(w => w.id === wsId);
      if (!ws) return;
      const file = ws.files.find(item => item.id === fileId);
      if (!confirm(`Delete ${file?.name || 'this file'} from disk?`)) return;
      try {
        await apiRequest(`/api/workspaces/${encodeURIComponent(wsId)}/files/${encodeURIComponent(fileId)}`, { method: 'DELETE' });
      } catch (error) {
        showToast(`Could not remove file: ${error.message}`);
        return;
      }
      ws.files = ws.files.filter(f => f.id !== fileId);
      renderWorkspacesTree();
      updateWorkspaceContextBanner();
      showToast('File deleted from disk');
    }

    async function deleteWorkspaceChat(wsId, chatId) {
      const ws = workspaces.find(w => w.id === wsId);
      try {
        await apiRequest(`/api/conversations/${encodeURIComponent(chatId)}`, { method: 'DELETE' });
      } catch (error) {
        showToast(`Could not delete chat: ${error.message}`);
        return;
      }
      if (ws) ws.chatIds = ws.chatIds.filter(id => id !== chatId);
      delete conversationsDB[chatId];
      if (state.activeConvId === chatId) startNewChat();
      renderWorkspacesTree();
      showToast('Workspace chat deleted');
    }

    function renderHistorySidebar() {
      const container = document.getElementById('historyContainer');
      if (!container) return;

      const groups = ['Today', 'Yesterday', 'Previous 7 Days', 'Older'];
      const q = state.searchQuery;

      container.innerHTML = groups.map(group => {
        const items = recentChats.filter(c => c.group === group && (!q || c.title.toLowerCase().includes(q)));
        if (items.length === 0) return '';
        return `
          <div>
            <div class="px-2 mb-1.5 text-[11px] font-semibold tracking-wider text-[#6E6E77] uppercase">${group}</div>
            <div class="space-y-0.5">
              ${items.map(c => `
                <div class="px-2.5 py-2 rounded-xl ${state.activeConvId === c.id ? 'bg-[#222228] text-white' : 'text-[#C4C4CC] hover:bg-[#1D1D22] hover:text-white'} flex items-center justify-between gap-2 text-[13px] transition group">
                  <button ${actionAttrs('loadConversation', [c.id])} class="truncate text-left flex-1 cursor-pointer">${escapeHtml(c.title)}</button>
                  <button ${actionAttrs('deleteRecentChat', [c.id])} title="Remove chat" class="opacity-0 group-hover:opacity-100 text-[#7C7C85] hover:text-red-400 px-1 cursor-pointer">&times;</button>
                </div>
              `).join('')}
            </div>
          </div>
        `;
      }).join('');
    }

    async function deleteRecentChat(chatId) {
      try {
        await apiRequest(`/api/conversations/${encodeURIComponent(chatId)}`, { method: 'DELETE' });
      } catch (error) {
        showToast(`Could not remove chat: ${error.message}`);
        return;
      }
      recentChats = recentChats.filter(c => c.id !== chatId);
      delete conversationsDB[chatId];
      if (state.activeConvId === chatId) startNewChat();
      renderHistorySidebar();
      showToast('Removed conversation');
    }

    function toggleOverflowMenu(e) {
      if (e) e.stopPropagation();
      const menu = document.getElementById('overflowMenu');
      const wasHidden = menu.classList.contains('hidden');
      closeMenus();
      if (wasHidden) menu.classList.remove('hidden');
    }

    function toggleModelDropdown(e) {
      if (e) e.stopPropagation();
      const dd = document.getElementById('modelDropdown');
      const wasHidden = dd.classList.contains('hidden');
      closeMenus();
      if (wasHidden) dd.classList.remove('hidden');
    }

    function toggleAttachPopover(e) {
      if (e) e.stopPropagation();
      const pop = document.getElementById('attachPopover');
      const wasHidden = pop.classList.contains('hidden');
      closeMenus();
      if (wasHidden) {
        renderComposerWorkspacePicker();
        pop.classList.remove('hidden');
      }
    }

    function toggleComposerWsSubmenu(e) {
      if (e) e.stopPropagation();
      const list = document.getElementById('composerWorkspaceList');
      const chev = document.getElementById('composerWsSubChevron');
      if (!list) return;
      const isHidden = list.classList.contains('hidden');
      renderComposerWorkspacePicker();
      list.classList.toggle('hidden', !isHidden);
      if (chev) chev.classList.toggle('rotate-90', isHidden);
    }

    function renderComposerWorkspacePicker() {
      const list = document.getElementById('composerWorkspaceList');
      if (!list) return;
      const noneOption = `
        <button ${actionAttrs('selectWorkspaceForCurrentChat', [null])} class="w-full px-2.5 py-1.5 rounded-lg hover:bg-[#282830] flex items-center justify-between text-[12px] ${!state.activeWorkspaceId ? 'text-white font-semibold bg-[#25252D]' : 'text-[#9A9AA2]'} cursor-pointer">
          <span>No workspace (General chat)</span>
          ${!state.activeWorkspaceId ? '<span class="text-[#10B981]">✓</span>' : ''}
        </button>
      `;
      const wsOptions = workspaces.map(ws => {
        const active = state.activeWorkspaceId === ws.id;
        return `
          <button ${actionAttrs('selectWorkspaceForCurrentChat', [ws.id])} class="w-full px-2.5 py-1.5 rounded-lg hover:bg-[#282830] flex items-center justify-between text-[12px] ${active ? 'text-white font-semibold bg-[#25252D]' : 'text-[#D4D4D8]'} cursor-pointer">
            <span class="flex items-center gap-1.5 truncate">
              <span class="w-1.5 h-1.5 rounded-full bg-[#A78BFA] shrink-0"></span>
              <span class="truncate">${escapeHtml(ws.name)}</span>
            </span>
            <span class="text-[10.5px] font-mono text-[#7C7C85] ml-2">${ws.files.length} files</span>
          </button>
        `;
      }).join('');
      list.innerHTML = noneOption + wsOptions;
    }

    async function selectWorkspaceForCurrentChat(wsId) {
      const activeConversation = state.activeConvId ? conversationsDB[state.activeConvId] : null;
      const previousWorkspaceId = activeConversation?.workspaceId || null;
      if (activeConversation && previousWorkspaceId !== wsId) {
        try {
          await apiRequest(`/api/conversations/${encodeURIComponent(state.activeConvId)}`, {
            method: 'PATCH',
            body: JSON.stringify({ workspace_id: wsId })
          });
        } catch (error) {
          showToast(`Could not move conversation: ${error.message}`);
          return;
        }
      }
      if (activeConversation && previousWorkspaceId !== wsId) {
        const previousWorkspace = workspaces.find(ws => ws.id === previousWorkspaceId);
        if (previousWorkspace) previousWorkspace.chatIds = previousWorkspace.chatIds.filter(id => id !== state.activeConvId);

        activeConversation.workspaceId = wsId;
        if (wsId) {
          const nextWorkspace = workspaces.find(ws => ws.id === wsId);
          if (nextWorkspace && !nextWorkspace.chatIds.includes(state.activeConvId)) nextWorkspace.chatIds.unshift(state.activeConvId);
          recentChats = recentChats.filter(chat => chat.id !== state.activeConvId);
        } else if (!recentChats.some(chat => chat.id === state.activeConvId)) {
          recentChats.unshift({ id: state.activeConvId, title: activeConversation.title, group: 'Today' });
        }
      }
      state.activeWorkspaceId = wsId;
      updateWorkspaceContextBanner();
      renderWorkspacesTree();
      renderHistorySidebar();
      closeMenus();
      if (wsId) {
        const ws = workspaces.find(w => w.id === wsId);
        if (ws) {
          document.getElementById('sessionBannerPill').textContent = `Workspace: ${ws.name}`;
          showToast(`Selected workspace "${ws.name}" for chat`);
        }
      } else {
        document.getElementById('sessionBannerPill').textContent = 'General chat';
        showToast('Detached workspace from chat');
      }
    }

    function createId(prefix) {
      const randomPart = Math.random().toString(36).slice(2, 9);
      return `${prefix}-${Date.now()}-${randomPart}`;
    }

    function triggerLocalUpload(kind) {
      closeMenus();
      const input = document.getElementById(kind === 'image' ? 'hiddenImageInput' : 'hiddenFileInput');
      if (input) {
        input.value = '';
        input.click();
      }
    }

    function handleLocalFileUpload(event, kind) {
      const files = Array.from(event.target.files || []);
      if (files.length === 0) return;
      const f = files[0];
      const kb = Math.max(1, Math.round(f.size / 1024));
      const ext = `.${f.name.split('.').pop().toLowerCase()}`;
      const supported = new Set(['.txt', '.md', '.rst', '.py', '.js', '.ts', '.tsx', '.jsx', '.json', '.csv', '.html', '.htm', '.css', '.sql', '.yaml', '.yml', '.toml', '.xml', '.sh', '.bat', '.log', '.pdf', '.docx', '.xlsx', '.jpg', '.jpeg', '.png']);
      if (!supported.has(ext)) {
        showToast(`Unsupported attachment type: ${ext || 'unknown'}`);
        event.target.value = '';
        return;
      }
      if (f.size > 25 * 1024 * 1024) {
        showToast('Attachments are limited to 25 MB');
        event.target.value = '';
        return;
      }
      if (files.length > 1) showToast('Only the first selected file will be attached');
      state.attachment = { file: f, label: `${f.name} (${kb} KB)` };
      document.getElementById('attachmentName').textContent = state.attachment.label;
      document.getElementById('attachmentChip').classList.remove('hidden');
      showToast(`Attached ${kind === 'image' ? 'image' : 'file'}: ${f.name}`);
    }

    function closeMenus() {
      ['overflowMenu', 'modelDropdown', 'attachPopover', 'composerWorkspaceList'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.classList.add('hidden');
      });
      const chev = document.getElementById('composerWsSubChevron');
      if (chev) chev.classList.remove('rotate-90');
    }

    function actionAttrs(action, args = [], pass = '') {
      const encodedArgs = args.length ? ` data-args="${encodeURIComponent(JSON.stringify(args))}"` : '';
      const passAttribute = pass ? ` data-pass="${pass}"` : '';
      const keepMenusOpen = ['toggleOverflowMenu', 'toggleModelDropdown', 'toggleAttachPopover'].includes(action)
        ? ' data-keep-menus-open="true"'
        : '';
      return `data-action-event="click" data-action="${action}"${encodedArgs}${passAttribute}${keepMenusOpen}`;
    }

    function bindUIActions() {
      if (document.documentElement.dataset.uiActionsBound === 'true') return;
      document.documentElement.dataset.uiActionsBound = 'true';

      ['click', 'input', 'change', 'keydown'].forEach(eventName => {
        document.addEventListener(eventName, event => {
          const target = event.target.closest(`[data-action-event="${eventName}"]`);
          if (!target) {
            if (eventName === 'click' && !event.target.closest('#attachPopover, #overflowMenu, #modelDropdown')) closeMenus();
            return;
          }
          if (target.dataset.key && target.dataset.key !== event.key) return;
          if (target.dataset.key) event.preventDefault();

          const handler = window[target.dataset.action];
          if (typeof handler !== 'function') {
            console.error(`Unknown UI action: ${target.dataset.action}`);
            return;
          }

          let args = [];
          try {
            args = JSON.parse(decodeURIComponent(target.dataset.args || '%5B%5D'));
          } catch (error) {
            console.error(`Invalid arguments for UI action: ${target.dataset.action}`, error);
            return;
          }

          const passValue = {
            event,
            element: target,
            value: target.value,
            checked: target.checked
          }[target.dataset.pass];
          if (target.dataset.pass) {
            if (target.dataset.action === 'handleLocalFileUpload') args.unshift(passValue);
            else args.push(passValue);
          }
          handler(...args);

          if (eventName === 'click') {
            const insideMenu = Boolean(target.closest('#attachPopover, #overflowMenu, #modelDropdown'));
            if (!insideMenu && !target.hasAttribute('data-keep-menus-open')) closeMenus();
          }
        });
      });
    }

    function toggleClassForCheckbox(elementId, className, isChecked) {
      const element = document.getElementById(elementId);
      if (element) element.classList.toggle(className, !isChecked);
    }

    function setTextFromInput(elementId, value) {
      const element = document.getElementById(elementId);
      if (element) element.textContent = value;
      saveLocalPreferences();
    }

    function saveSystemPrompt(value) {
      state.systemPrompt = String(value || '').trim();
      saveLocalPreferences();
    }

    function selectActiveModel(modelName, mode, quantInfo) {
      state.activeModel = modelName;
      if (mode === 'local' || mode === 'cloud') state.providerMode = mode;
      document.getElementById('composerModelLabel').textContent = modelName;
      const metricName = document.getElementById('metricModelName');
      const metricQuant = document.getElementById('metricQuant');
      if (metricName) metricName.textContent = modelName;
      if (metricQuant && quantInfo) metricQuant.textContent = quantInfo;
      closeMenus();
      showToast(`Switched active model to ${modelName}`);
    }

    function startNewChat() {
      cancelMessageEdit();
      state.chatViewRevision += 1;
      state.temporaryMessages = [];
      state.activeConvId = null;
      state.activeWorkspaceId = null;
      state.temporaryMode = false;
      syncTemporaryButtonsUI();
      updateWorkspaceContextBanner();
      document.getElementById('welcomeView').classList.remove('hidden');
      document.getElementById('messagesList').classList.add('hidden');
      document.getElementById('messagesList').innerHTML = '';
      document.getElementById('sessionBannerPill').textContent = 'Started a new chat';
      renderWorkspacesTree();
      renderHistorySidebar();
      if (window.innerWidth < 1024) toggleSidebar(false);
    }

    function syncTemporaryButtonsUI() {
      const sideBtn = document.getElementById('sidebarTempBtn');
      const headBtn = document.getElementById('headerTempBtn');
      if (state.temporaryMode) {
        if (sideBtn) sideBtn.classList.add('border-[#A78BFA]', 'text-white', 'bg-[#26262F]');
        if (headBtn) headBtn.classList.add('text-[#A78BFA]', 'bg-[#22222A]');
      } else {
        if (sideBtn) sideBtn.classList.remove('border-[#A78BFA]', 'text-white', 'bg-[#26262F]');
        if (headBtn) headBtn.classList.remove('text-[#A78BFA]', 'bg-[#22222A]');
      }
    }

    function toggleTemporaryMode() {
      cancelMessageEdit();
      state.temporaryMode = !state.temporaryMode;
      const pill = document.getElementById('sessionBannerPill');
      syncTemporaryButtonsUI();
      if (state.temporaryMode) {
        state.chatViewRevision += 1;
        state.temporaryMessages = [];
        state.activeConvId = null;
        document.getElementById('welcomeView').classList.remove('hidden');
        document.getElementById('messagesList').classList.add('hidden');
        document.getElementById('messagesList').innerHTML = '';
        pill.textContent = 'Temporary chat • Not saved to history';
        showToast('Temporary ephemeral session enabled');
      } else {
        startNewChat();
        showToast('Returned to standard local history');
      }
    }

    function setThinkMode(enabled) {
      state.thinkMode = Boolean(enabled);
      const btn = document.getElementById('thinkToggleBtn');
      const label = document.getElementById('thinkToggleLabel');
      const chk = document.getElementById('settingThinkCheckbox');
      if (chk) chk.checked = state.thinkMode;
      if (!btn) return;
      btn.setAttribute('aria-pressed', String(state.thinkMode));
      btn.title = state.thinkMode ? 'Think mode on: use low reasoning effort' : 'Think mode off: prioritize a direct, faster reply';
      if (label) label.textContent = state.thinkMode ? 'Think On' : 'Think Off';
      if (state.thinkMode) {
        btn.classList.add('bg-[#242429]', 'border-[#34343B]', 'text-[#E4E4E7]');
        btn.classList.remove('bg-transparent', 'border-transparent', 'text-[#7C7C85]');
      } else {
        btn.classList.remove('bg-[#242429]', 'border-[#34343B]', 'text-[#E4E4E7]');
        btn.classList.add('bg-transparent', 'border-transparent', 'text-[#7C7C85]');
      }
      saveLocalPreferences();
    }

    function toggleThinkMode() {
      setThinkMode(!state.thinkMode);
    }

    function clearAttachment() {
      state.attachment = null;
      document.getElementById('attachmentChip').classList.add('hidden');
    }

    function attachWorkspaceFile(workspaceId, fileLabel) {
      const workspace = workspaces.find(item => item.id === workspaceId);
      showToast(workspace?.rag?.indexed
        ? `Enable RAG and ask about ${fileLabel}`
        : 'Index this workspace to make its files available to RAG');
    }

    function setVoiceActivity(activity) {
      const indicator = document.getElementById('voiceActivityIndicator');
      const label = document.getElementById('voiceActivityLabel');
      const dot = document.getElementById('voiceActivityDot');
      if (!indicator || !label || !dot) return;
      const states = {
        listening: { label: 'Listening', color: 'bg-red-400', pulse: true },
        transcribing: { label: 'Transcribing', color: 'bg-amber-400', pulse: true },
        preparing: { label: 'Preparing voice', color: 'bg-[#A78BFA]', pulse: true },
        reading: { label: 'Reading response', color: 'bg-[#A78BFA]', pulse: true }
      };
      const current = states[activity];
      if (!current) {
        indicator.classList.add('hidden');
        indicator.classList.remove('inline-flex');
        return;
      }
      label.textContent = current.label;
      dot.className = `w-1.5 h-1.5 rounded-full ${current.color}${current.pulse ? ' animate-pulse' : ''}`;
      indicator.classList.remove('hidden');
      indicator.classList.add('inline-flex');
    }

    async function toggleVoiceInput() {
      const mic = document.getElementById('micBtn');
      if (state.voiceListening && state.voiceRecorder) {
        state.voiceRecorder.stop();
        state.voiceListening = false;
        setVoiceActivity('transcribing');
        mic.classList.remove('text-red-400', 'bg-red-500/15');
        mic.title = 'Voice input (Whisper local)';
        return;
      }

      if (!state.audio?.whisper?.ready) {
        showToast('Configure a local Whisper model before using voice input');
        return;
      }

      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        showToast('This browser does not support audio recording');
        return;
      }
      try {
        state.voiceStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        state.voiceChunks = [];
        const preferredType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : undefined;
        state.voiceRecorder = new MediaRecorder(state.voiceStream, preferredType ? { mimeType: preferredType } : undefined);
        state.voiceRecorder.addEventListener('dataavailable', event => {
          if (event.data.size) state.voiceChunks.push(event.data);
        });
        state.voiceRecorder.addEventListener('stop', async () => {
          const recorder = state.voiceRecorder;
          state.voiceStream?.getTracks().forEach(track => track.stop());
          state.voiceStream = null;
          state.voiceRecorder = null;
          const extension = recorder?.mimeType.includes('mp4') ? 'mp4' : 'webm';
          const blob = new Blob(state.voiceChunks, { type: recorder?.mimeType || 'audio/webm' });
          state.voiceChunks = [];
          if (!blob.size) {
            setVoiceActivity(null);
            return;
          }
          const form = new FormData();
          form.append('file', new File([blob], `recording.${extension}`, { type: blob.type }));
          if (state.speechLanguage !== 'auto') form.append('language', state.speechLanguage);
          try {
            const result = await apiRequest('/api/audio/transcribe', { method: 'POST', body: form });
            const input = document.getElementById('composerInput');
            input.value = `${input.value}${input.value ? ' ' : ''}${result.text}`;
            autoResizeTextarea(input);
            input.focus();
            showToast('Speech transcribed locally');
          } catch (error) {
            showToast(`Speech recognition unavailable: ${error.message}`);
          } finally {
            setVoiceActivity(null);
          }
        });
        state.voiceRecorder.start();
        state.voiceListening = true;
        setVoiceActivity('listening');
        mic.classList.add('text-red-400', 'bg-red-500/15');
        mic.title = 'Stop recording';
        showToast('Recording… select the microphone again to transcribe');
      } catch (error) {
        state.voiceStream?.getTracks().forEach(track => track.stop());
        state.voiceStream = null;
        state.voiceListening = false;
        setVoiceActivity(null);
        mic.classList.remove('text-red-400', 'bg-red-500/15');
        showToast(`Could not start microphone: ${error.message}`);
      }
    }

    async function loadConversation(convId) {
      const conv = conversationsDB[convId];
      if (!conv) return;
      cancelMessageEdit();
      state.chatViewRevision += 1;
      const viewRevision = state.chatViewRevision;
      state.temporaryMessages = [];
      state.activeConvId = convId;
      state.activeWorkspaceId = conv.workspaceId || null;
      state.temporaryMode = false;
      syncTemporaryButtonsUI();
      updateWorkspaceContextBanner();

      document.getElementById('welcomeView').classList.add('hidden');
      const list = document.getElementById('messagesList');
      list.classList.remove('hidden');
      list.innerHTML = '';

      document.getElementById('sessionBannerPill').textContent = conv.title;
      if (!conv.messagesLoaded) {
        const loading = document.createElement('div');
        loading.className = 'max-w-3xl mx-auto text-[13px] text-[#9A9AA2] italic px-1 py-2';
        loading.textContent = 'Loading conversation…';
        list.appendChild(loading);
        try {
          const detail = await apiRequest(`/api/conversations/${encodeURIComponent(convId)}`);
          if (state.chatViewRevision !== viewRevision || state.activeConvId !== convId) return;
          conv.messages = (detail.messages || []).map(message => ({
            ...message,
            intro: message.intro || message.text || '',
            persisted: true
          }));
          conv.messagesLoaded = true;
          conv.workspaceId = detail.workspaceId || null;
          state.activeWorkspaceId = conv.workspaceId;
          updateWorkspaceContextBanner();
        } catch (error) {
          if (state.chatViewRevision !== viewRevision || state.activeConvId !== convId) return;
          list.innerHTML = '';
          const failure = document.createElement('div');
          failure.className = 'max-w-3xl mx-auto text-[13px] text-red-300 px-1 py-2';
          failure.textContent = `Could not load conversation: ${error.message}`;
          list.appendChild(failure);
          showToast(`Could not load conversation: ${error.message}`);
          return;
        }
      }
      list.innerHTML = '';
      conv.messages.forEach(msg => appendMessageToDOM(msg));

      renderWorkspacesTree();
      renderHistorySidebar();
      if (window.innerWidth < 1024) toggleSidebar(false);
    }

    function selectQuickPrompt(type) {
      const prompts = {
        goal: 'Design a privacy-first local RAG pipeline using FastAPI, SQLite FTS5, and Qwen2.5 3B.',
        photo: 'Analyze this architecture diagram and suggest latency optimizations for SSE streaming.',
        file: 'Review main.py for async thread-safety and proper SSE disconnect handling.',
        chart: 'Create a bar chart from this sample data (label, value): North, 12; South, 8; West, 15.'
      };
      if (type === 'photo') {
        showToast('Image understanding is not available with the current local model backend');
        return;
      }
      if (type === 'file') {
        document.getElementById('composerInput').value = prompts[type];
        autoResizeTextarea(document.getElementById('composerInput'));
        triggerLocalUpload('file');
        return;
      }
      const input = document.getElementById('composerInput');
      input.value = prompts[type] || '';
      autoResizeTextarea(input);
      sendMessage();
    }

    function togglePromptExamples() {
      const panel = document.getElementById('promptExamplesPanel');
      const button = document.querySelector('[data-action="togglePromptExamples"]');
      if (!panel) return;
      const opening = panel.classList.contains('hidden');
      panel.classList.toggle('hidden', !opening);
      if (button) button.setAttribute('aria-expanded', String(opening));
    }

    function insertPromptExample(example) {
      const input = document.getElementById('composerInput');
      if (!input || typeof example !== 'string') return;
      input.value = example;
      autoResizeTextarea(input);
      input.focus();
    }

    function autoResizeTextarea(el) {
      el.style.height = 'auto';
      el.style.height = Math.min(el.scrollHeight, 144) + 'px';
    }

    function handleComposerKeydown(e) {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
      }
    }

    async function sendMessage() {
      if (state.isSending) return;
      const activeConversation = state.activeConvId && conversationsDB[state.activeConvId];
      if (activeConversation && !activeConversation.messagesLoaded) {
        await loadConversation(state.activeConvId);
        if (!activeConversation.messagesLoaded) return;
      }
      const input = document.getElementById('composerInput');
      const rawText = input.value.trim();
      const currentAttachment = state.attachment;
      if (!rawText && !currentAttachment) return;
      if (!state.runtime?.ready) {
        showToast('Load a local GGUF model before sending a chat message');
        return;
      }
      if (state.editingMessageId) {
        if (!rawText) {
          showToast('Enter the edited message before sending');
          return;
        }
        await resendEditedMessage(state.editingMessageId, rawText);
        return;
      }

      const attachedExtension = currentAttachment?.file ? `.${currentAttachment.file.name.split('.').pop().toLowerCase()}` : '';
      let effectivePrompt = rawText || (['.jpg', '.jpeg', '.png'].includes(attachedExtension) ? 'Describe the attached image.' : 'Review the attached file.');
      let chatAttachments = [];
      if (currentAttachment?.file) {
        const file = currentAttachment.file;
        const textExtensions = new Set(['.txt', '.md', '.py', '.js', '.ts', '.tsx', '.jsx', '.json', '.csv', '.html', '.css', '.sql', '.yaml', '.yml', '.toml', '.xml', '.sh', '.bat', '.log']);
        const extension = `.${file.name.split('.').pop().toLowerCase()}`;
        try {
          if (textExtensions.has(extension)) {
            if (file.size > 1024 * 1024) {
              showToast('Text and code attachments are limited to 1 MB');
              return;
            }
            const contents = await file.text();
            effectivePrompt = `${effectivePrompt}\n\nFile: ${file.name}\n\n\`\`\`\n${contents}\n\`\`\``;
          } else {
            const data = await new Promise((resolve, reject) => {
              const reader = new FileReader();
              reader.onload = () => resolve(reader.result);
              reader.onerror = () => reject(new Error('Could not read the selected file'));
              reader.readAsDataURL(file);
            });
            chatAttachments = [{ name: file.name, data }];
          }
        } catch (error) {
          showToast(`Could not read ${file.name}: ${error.message}`);
          return;
        }
      }
      const userPrompt = currentAttachment?.file ? `[Attached: ${currentAttachment.file.name}]\n${effectivePrompt}` : effectivePrompt;

      input.value = '';
      input.style.height = 'auto';
      clearAttachment();

      document.getElementById('welcomeView').classList.add('hidden');
      const list = document.getElementById('messagesList');
      list.classList.remove('hidden');

      const title = effectivePrompt.slice(0, 42) + (effectivePrompt.length > 42 ? '...' : '');
      if (!state.activeConvId && !state.temporaryMode) {
        const newId = createId('chat');
        conversationsDB[newId] = { title, workspaceId: state.activeWorkspaceId, messages: [], messagesLoaded: true };
        state.activeConvId = newId;
        document.getElementById('sessionBannerPill').textContent = title;

        if (state.activeWorkspaceId) {
          const ws = workspaces.find(w => w.id === state.activeWorkspaceId);
          if (ws) ws.chatIds.unshift(newId);
          renderWorkspacesTree();
        } else {
          recentChats.unshift({ id: newId, title, group: 'Today' });
          renderHistorySidebar();
        }
      }

      const userMsg = { id: createId('msg'), persisted: false, role: 'user', text: userPrompt };
      if (state.activeConvId && conversationsDB[state.activeConvId]) {
        conversationsDB[state.activeConvId].messages.push(userMsg);
      } else if (state.temporaryMode) {
        state.temporaryMessages.push(userMsg);
      }
      appendMessageToDOM(userMsg);

      const replyViewRevision = state.chatViewRevision;
      const replyConversationId = state.activeConvId;
      const replyIsTemporary = state.temporaryMode;
      const replyWorkspaceId = state.activeWorkspaceId;
      const history = replyIsTemporary
        ? state.temporaryMessages.slice(0, -1)
        : (replyConversationId && conversationsDB[replyConversationId]
          ? conversationsDB[replyConversationId].messages.slice(0, -1)
          : []);
      const sendButton = document.getElementById('composerSendBtn');
      state.isSending = true;
      if (sendButton) sendButton.disabled = true;
      const pendingReply = document.createElement('div');
      pendingReply.className = 'max-w-3xl mx-auto text-[13px] text-[#9A9AA2] italic px-1 py-2';
      pendingReply.textContent = 'VEDA is thinking…';
      list.appendChild(pendingReply);
      document.getElementById('chatScrollArea').scrollTop = document.getElementById('chatScrollArea').scrollHeight;
      try {
        const result = await apiRequest('/api/chat', {
          method: 'POST',
          body: JSON.stringify({
            conversation_id: replyIsTemporary ? null : replyConversationId,
            message_id: userMsg.id,
            title,
            workspace_id: replyWorkspaceId,
            prompt: effectivePrompt,
            model: state.activeModel,
            temperature: Number(document.getElementById('temperatureSlider')?.value || 0.6),
            top_p: Number(document.getElementById('topPSlider')?.value || 0.9),
            system_prompt: document.getElementById('systemPromptInput')?.value || '',
            think_mode: state.thinkMode,
            temporary: replyIsTemporary,
            use_rag: false,
            rag_mode: 'auto',
            history,
            attachments: chatAttachments
          })
        });
        backendConnected = true;
        userMsg.persisted = !replyIsTemporary;
        if (replyWorkspaceId && result.workspace_files) {
          const ws = workspaces.find(item => item.id === replyWorkspaceId);
          if (ws) { ws.files = result.workspace_files; renderWorkspacesTree(); updateWorkspaceContextBanner(); }
        }
        const reply = {
          id: result.assistant_message_id || createId('msg'),
          persisted: !replyIsTemporary,
          role: 'assistant',
          text: result.assistant.content,
          intro: result.assistant.content,
          sources: result.rag_sources || [],
          chart: result.chart || null
        };
        if (result.rag_attempted && !result.rag_sources?.length) {
          showToast(result.rag_mode === 'auto'
            ? 'No matching workspace text was found; VEDA answered using its model knowledge.'
            : 'RAG found no matching workspace text.');
        }
        if (replyIsTemporary) {
          state.temporaryMessages.push(reply);
        } else if (replyConversationId && conversationsDB[replyConversationId]) {
          conversationsDB[replyConversationId].messages.push(reply);
        }
        const sameVisibleChat = replyIsTemporary
          ? state.chatViewRevision === replyViewRevision && state.temporaryMode
          : state.activeConvId === replyConversationId && !state.temporaryMode;
        if (sameVisibleChat) {
          pendingReply.remove();
          appendMessageToDOM(reply);
          if (state.autoReadResponses) speakChatMessage(reply.id);
        } else {
          pendingReply.remove();
        }
      } catch (error) {
        pendingReply.textContent = `VEDA could not reply: ${error.message}`;
        pendingReply.classList.remove('italic', 'text-[#9A9AA2]');
        pendingReply.classList.add('text-red-300');
        showToast(`Could not get a reply: ${error.message}`);
      } finally {
        state.isSending = false;
        if (sendButton) sendButton.disabled = false;
      }
    }

    function escapeHtml(str) {
      return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function highlightCodeSyntax(rawCode) {
      const escaped = escapeHtml(rawCode);
      const tokenRegex = /(#.*$|--.*$)|(&quot;.*?&quot;|&#39;.*?&#39;|".*?"|'.*?')|\b(def|class|from|import|return|async|await|if|else|elif|for|with|in|not|SELECT|FROM|WHERE|GROUP BY|ORDER BY|LIMIT|CREATE|VIRTUAL|TABLE|USING|AS)\b|\b(\d+(?:\.\d+)?)\b/gm;

      return escaped.replace(tokenRegex, (match, comment, str, kw, num) => {
        if (comment) return `<span class="tok-com">${comment}</span>`;
        if (str) return `<span class="tok-str">${str}</span>`;
        if (kw) return `<span class="tok-kw">${kw}</span>`;
        if (num) return `<span class="tok-num">${num}</span>`;
        return match;
      });
    }

    function renderCodeFence(rawCode, language, codeId) {
      const cleanLanguage = language.trim().split(/\s+/)[0] || 'code';
      return `
        <div class="mt-3 rounded-2xl bg-[#16161A] border border-[#2A2A32] overflow-hidden">
          <div class="px-3.5 py-2 bg-[#1D1D23] border-b border-[#272730] flex items-center justify-between text-[12px] text-[#9A9AA2]">
            <span class="font-mono">${escapeHtml(cleanLanguage)}</span>
            <div class="flex items-center gap-2">
              <button ${actionAttrs('formatCodeBlock', [codeId])} class="px-2 py-0.5 rounded-lg hover:bg-[#2A2A33] text-[#A78BFA] font-medium cursor-pointer">Format</button>
              <button ${actionAttrs('toggleLineNumbers', [codeId])} class="px-2 py-0.5 rounded-lg hover:bg-[#2A2A33] text-[#C4C4CC] cursor-pointer"># Lines</button>
              <button ${actionAttrs('copyCodeBlock', [codeId], 'element')} class="px-2 py-0.5 rounded-lg hover:bg-[#2A2A33] text-[#E4E4E7] cursor-pointer">Copy</button>
            </div>
          </div>
          <pre id="pre-${codeId}" data-raw="${encodeURIComponent(rawCode)}" data-lines="false" class="code-block-pre p-4 text-[12.5px] text-[#E4E4E7] overflow-x-auto leading-relaxed">${highlightCodeSyntax(rawCode)}</pre>
        </div>`;
    }

    function formatAssistantMarkdown(text, messageId) {
      const codeBlocks = [];
      const withPlaceholders = String(text || '').replace(/```([^\n]*)\r?\n([\s\S]*?)```/g, (_, language, code) => {
        const index = codeBlocks.length;
        const codeId = `${messageId}-code-${index}`;
        codeBlocks.push(renderCodeFence(code.replace(/\r?\n$/, ''), language, codeId));
        return `\u0000VEDA_CODE_${index}\u0000`;
      });
      let html = escapeHtml(withPlaceholders)
        .replace(/\*\*(.*?)\*\*/g, '<strong class="text-white font-semibold">$1</strong>')
        .replace(/`([^`]+)`/g, '<code class="px-1.5 py-0.5 rounded bg-[#222228] font-mono text-[12.5px] text-[#E4E4E7]">$1</code>')
        .replace(/^(#{1,3})\s+(.+)$/gm, '<div class="mt-3 mb-1 text-white font-semibold">$2</div>')
        .replace(/^[-*]\s+(.+)$/gm, '<div>• $1</div>')
        .replace(/^(\d+)\.\s+(.+)$/gm, '<div>$1. $2</div>')
        .replace(/\n/g, '<br/>');
      codeBlocks.forEach((block, index) => {
        html = html.replace(`\u0000VEDA_CODE_${index}\u0000`, block);
      });
      return html;
    }

    function messageActionButton(action, messageId, title, icon) {
      const paths = {
        copy: '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V5a2 2 0 00-2-2H5a2 2 0 00-2 2v9a2 2 0 002 2h3"/>',
        edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 013 3L9 17l-4 1 1-4Z"/>',
        use: '<path d="M5 12h13"/><path d="m13 6 6 6-6 6"/>',
        delete: '<path d="M3 6h18M8 6V4h8v2m3 0-1 14H6L5 6m5 4v6m4-6v6"/>',
        speak: '<path d="M11 5 6 9H3v6h3l5 4V5Z"/><path d="M15.5 8.5a5 5 0 010 7M18.5 5.5a9 9 0 010 13"/>'
      };
      const color = icon === 'delete' ? 'text-[#FCA5A5] hover:text-red-300' : icon === 'edit' || icon === 'use' || icon === 'speak' ? 'text-[#C4B5FD] hover:text-white' : 'text-[#C4C4CC] hover:text-white';
      return `<button type="button" ${actionAttrs(action, [messageId])} title="${escapeHtml(title)}" aria-label="${escapeHtml(title)}" class="w-7 h-7 inline-flex items-center justify-center rounded-lg hover:bg-[#292930] ${color} transition cursor-pointer focus-visible:outline focus-visible:outline-1 focus-visible:outline-[#A78BFA]"><svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24">${paths[icon]}</svg></button>`;
    }

    function activeMessages() {
      if (state.temporaryMode) return state.temporaryMessages;
      const conversation = state.activeConvId ? conversationsDB[state.activeConvId] : null;
      return conversation?.messages || [];
    }

    function renderActiveMessages() {
      const list = document.getElementById('messagesList');
      if (!list) return;
      list.innerHTML = '';
      list.classList.toggle('hidden', activeMessages().length === 0);
      document.getElementById('welcomeView')?.classList.toggle('hidden', activeMessages().length > 0);
      activeMessages().forEach(message => appendMessageToDOM(message));
    }

    function copyChatMessage(messageId) {
      const message = activeMessages().find(item => item.id === messageId);
      if (!message) return;
      copyTextToClipboard(message.text || message.intro || '');
      showToast(message.role === 'assistant' ? 'Response copied' : 'Message copied');
    }

    function speakChatMessage(messageId) {
      const message = activeMessages().find(item => item.id === messageId);
      if (!message) return;
      speakText(message.text || message.intro || '', state.speechLanguage);
    }

    function setSpeechLanguage(language) {
      state.speechLanguage = ['auto', 'en', 'hi', 'mr'].includes(language) ? language : 'auto';
      saveLocalPreferences();
      showToast(`Read-aloud voice: ${{ auto: 'Auto detect', en: 'English', hi: 'Hindi', mr: 'Marathi' }[state.speechLanguage]}`);
    }

    function setAutoReadResponses(enabled) {
      state.autoReadResponses = Boolean(enabled);
      saveLocalPreferences();
      showToast(state.autoReadResponses ? 'VEDA will read new responses aloud' : 'Automatic read aloud is off');
    }

    function useChatMessageAsPrompt(messageId) {
      const message = activeMessages().find(item => item.id === messageId);
      if (!message) return;
      const input = document.getElementById('composerInput');
      input.value = message.text || message.intro || '';
      autoResizeTextarea(input);
      input.focus();
      showToast('Response added to the message box; edit or send it');
    }

    function editUserMessage(messageId) {
      if (state.isSending) {
        showToast('Wait for VEDA to finish replying before editing a message');
        return;
      }
      const message = activeMessages().find(item => item.id === messageId);
      if (!message || message.role !== 'user') return;
      state.editingMessageId = messageId;
      const input = document.getElementById('composerInput');
      input.value = message.text || '';
      input.placeholder = 'Edit message and send to regenerate…';
      autoResizeTextarea(input);
      document.getElementById('messageEditNotice')?.classList.remove('hidden');
      input.focus();
      showToast('Edit the message, then send it to regenerate VEDA’s response');
    }

    function cancelMessageEdit() {
      state.editingMessageId = null;
      const input = document.getElementById('composerInput');
      if (input) input.placeholder = 'Message VEDA...';
      document.getElementById('messageEditNotice')?.classList.add('hidden');
    }

    async function resendEditedMessage(messageId, text) {
      const messages = activeMessages();
      const index = messages.findIndex(item => item.id === messageId && item.role === 'user');
      if (index < 0) {
        cancelMessageEdit();
        showToast('That message is no longer in this chat');
        return;
      }
      try {
        if (!state.temporaryMode && state.activeConvId && messages[index].persisted !== false) {
          await apiRequest(`/api/conversations/${encodeURIComponent(state.activeConvId)}/messages/${encodeURIComponent(messageId)}/revise`, { method: 'POST' });
        }
      } catch (error) {
        showToast(`Could not edit message: ${error.message}`);
        return;
      }
      messages.splice(index);
      const input = document.getElementById('composerInput');
      input.value = text;
      input.placeholder = 'Message VEDA...';
      input.style.height = 'auto';
      autoResizeTextarea(input);
      state.editingMessageId = null;
      document.getElementById('messageEditNotice')?.classList.add('hidden');
      renderActiveMessages();
      await sendMessage();
    }

    async function deleteChatMessage(messageId) {
      if (state.isSending) {
        showToast('Wait for VEDA to finish replying before changing messages');
        return;
      }
      const messages = activeMessages();
      const index = messages.findIndex(item => item.id === messageId);
      if (index < 0) return;
      let deletedIds = [messageId];
      if (messages[index].role === 'user' && messages[index + 1]?.role === 'assistant') {
        deletedIds.push(messages[index + 1].id);
      }
      try {
        if (!state.temporaryMode && state.activeConvId && messages[index].persisted !== false) {
          const result = await apiRequest(`/api/conversations/${encodeURIComponent(state.activeConvId)}/messages/${encodeURIComponent(messageId)}`, { method: 'DELETE' });
          deletedIds = result.deleted_ids || deletedIds;
        }
      } catch (error) {
        showToast(`Could not delete message: ${error.message}`);
        return;
      }
      for (let i = messages.length - 1; i >= 0; i -= 1) {
        if (deletedIds.includes(messages[i].id)) messages.splice(i, 1);
      }
      if (state.editingMessageId && deletedIds.includes(state.editingMessageId)) cancelMessageEdit();
      renderActiveMessages();
      showToast(deletedIds.length > 1 ? 'Message and response deleted' : 'Message deleted');
    }

    async function exportCurrentChatMarkdown() {
      const conversation = state.activeConvId ? conversationsDB[state.activeConvId] : null;
      if (conversation && !conversation.messagesLoaded) {
        try {
          const detail = await apiRequest(`/api/conversations/${encodeURIComponent(state.activeConvId)}`);
          conversation.messages = detail.messages || [];
          conversation.messagesLoaded = true;
        } catch (error) {
          showToast(`Could not load chat for export: ${error.message}`);
          return;
        }
      }
      const messages = state.temporaryMode ? state.temporaryMessages : (conversation?.messages || []);
      if (!messages.length) {
        showToast('There are no messages in this chat to export');
        return;
      }
      const title = conversation?.title || document.getElementById('sessionBannerPill')?.textContent?.trim() || 'VEDA Chat';
      const sections = messages.map(message => {
        const label = message.role === 'assistant' ? 'VEDA' : 'You';
        const content = String(message.text || message.intro || '').trim();
        return `### ${label}\n\n${content}`;
      });
      const markdown = `# ${title}\n\n_Exported from VEDA · ${new Date().toLocaleString()}_\n\n---\n\n${sections.join('\n\n---\n\n')}\n`;
      const blob = new Blob([markdown], { type: 'text/markdown;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      const fileName = title.replace(/[<>:"/\\|?*\x00-\x1f]/g, '-').trim().replace(/\s+/g, '-').slice(0, 80) || 'veda-chat';
      link.href = url;
      link.download = `${fileName}.md`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      closeMenus();
      showToast('Chat exported as formatted Markdown');
    }

    function appendMessageToDOM(msg) {
      const list = document.getElementById('messagesList');
      const wrapper = document.createElement('div');
      const messageId = msg.id || createId('msg');
      msg.id = messageId;
      wrapper.id = `chat-message-${messageId}`;
      wrapper.className = 'max-w-3xl mx-auto group/chat-message';

      if (msg.role === 'user') {
        wrapper.innerHTML = `
          <div class="flex flex-col items-end">
            <div class="max-w-[82%] px-4 py-3 rounded-3xl bg-[#222228] border border-[#2F2F37] text-[14.5px] text-white leading-relaxed whitespace-pre-wrap">${escapeHtml(msg.text)}</div>
            <div class="mt-1 flex items-center gap-1 text-[11px] text-[#8E8E98]">
              ${messageActionButton('copyChatMessage', messageId, 'Copy message', 'copy')}
              ${messageActionButton('editUserMessage', messageId, 'Edit and resend', 'edit')}
              ${messageActionButton('deleteChatMessage', messageId, 'Delete message and response', 'delete')}
            </div>
          </div>
        `;
      } else {
        const uid = 'blk-' + Math.random().toString(36).slice(2, 9);
        const thoughtHtml = msg.thoughtTime ? `
          <div class="mb-3">
            <button ${actionAttrs('toggleThoughtBlock', [uid])} class="inline-flex items-center gap-2 text-[12.5px] font-medium text-[#9A9AA2] hover:text-white transition cursor-pointer">
              <svg class="w-4 h-4 text-[#A78BFA]" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path d="M12 2l2.4 7.2L22 12l-7.6 2.8L12 22l-2.4-7.2L2 12l7.6-2.8L12 2z"/></svg>
              <span>Thought for ${msg.thoughtTime}</span>
              <svg id="chev-${uid}" class="w-3.5 h-3.5 transition-transform" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>
            </button>
            <div id="thought-${uid}" class="mt-2 pl-3.5 border-l-2 border-[#2E2E36] text-[13px] text-[#8E8E98] leading-relaxed">
              ${escapeHtml(msg.thoughtText || '')}
            </div>
          </div>
        ` : '';

        const codeHtml = msg.code ? `
          <div class="mt-3 rounded-2xl bg-[#16161A] border border-[#2A2A32] overflow-hidden">
            <div class="px-3.5 py-2 bg-[#1D1D23] border-b border-[#272730] flex items-center justify-between text-[12px] text-[#9A9AA2]">
              <span class="font-mono">${escapeHtml(msg.codeLang || 'code')}</span>
              <div class="flex items-center gap-2">
                <button ${actionAttrs('formatCodeBlock', [uid])} class="px-2 py-0.5 rounded-lg hover:bg-[#2A2A33] text-[#A78BFA] font-medium cursor-pointer">Format</button>
                <button ${actionAttrs('toggleLineNumbers', [uid])} class="px-2 py-0.5 rounded-lg hover:bg-[#2A2A33] text-[#C4C4CC] cursor-pointer"># Lines</button>
                <button ${actionAttrs('copyCodeBlock', [uid], 'element')} class="px-2 py-0.5 rounded-lg hover:bg-[#2A2A33] text-[#E4E4E7] cursor-pointer">Copy</button>
              </div>
            </div>
            <pre id="pre-${uid}" data-raw="${encodeURIComponent(msg.code)}" data-lines="false" class="code-block-pre p-4 text-[12.5px] text-[#E4E4E7] overflow-x-auto leading-relaxed">${highlightCodeSyntax(msg.code)}</pre>
          </div>
        ` : '';

        const chartHtml = msg.chart ? renderChatChartCard(msg.chart) : '';
        wrapper.innerHTML = `
          <div class="flex items-start gap-3">
            <div class="w-8 h-8 rounded-full bg-[#1C1C22] border border-[#2E2E36] flex items-center justify-center shrink-0 mt-0.5">
              <svg class="w-4 h-4 text-white" fill="none" stroke="currentColor" stroke-width="2.3" viewBox="0 0 24 24">
                <path d="M7 8l5 9 5-9" stroke-linecap="round" stroke-linejoin="round"/>
              </svg>
            </div>
            <div class="flex-1 min-w-0">
              ${thoughtHtml}
              <div class="text-[14.5px] text-[#E4E4E7] leading-relaxed">${formatAssistantMarkdown(msg.intro || '', uid)}</div>
              ${chartHtml}
              ${codeHtml}
              <div class="mt-1 flex items-center gap-1 text-[11px] text-[#8E8E98]">
                ${messageActionButton('copyChatMessage', messageId, 'Copy response', 'copy')}
                ${messageActionButton('speakChatMessage', messageId, 'Read response aloud', 'speak')}
                ${messageActionButton('useChatMessageAsPrompt', messageId, 'Use response as a message', 'use')}
                ${messageActionButton('deleteChatMessage', messageId, 'Delete response', 'delete')}
              </div>
            </div>
          </div>
        `;
      }

      list.appendChild(wrapper);
      const scrollArea = document.getElementById('chatScrollArea');
      scrollArea.scrollTop = scrollArea.scrollHeight;
    }

    function renderChatChartCard(chart) {
      const maxVal = Math.max(...chart.items.map(i => i.value), 1);
      return `
        <div class="mt-3.5 p-4 rounded-2xl bg-[#16161B] border border-[#2A2A33] space-y-3">
          <div class="flex items-start justify-between gap-2">
            <div>
              <div class="text-[14px] font-bold text-white">${escapeHtml(chart.title)}</div>
              <div class="text-[11.5px] text-[#8E8E98]">${escapeHtml(chart.subtitle || '')}</div>
            </div>
            <span class="px-2.5 py-0.5 rounded-full bg-[#22222A] font-mono text-[11px] text-[#A78BFA]">Interactive Chart</span>
          </div>
          <div class="space-y-2.5 pt-1">
            ${chart.items.map(item => {
              const pct = Math.max(8, Math.round((item.value / maxVal) * 100));
              return `
                <div class="space-y-1">
                  <div class="flex justify-between text-[12px]">
                    <span class="text-[#D4D4D8] font-medium">${escapeHtml(item.label)}</span>
                    <span class="font-mono font-semibold text-white">${item.value}${escapeHtml(chart.unit || '')}</span>
                  </div>
                  <div class="h-2.5 w-full rounded-full bg-[#222229] overflow-hidden">
                    <div style="width: ${pct}%; background-color: ${item.color || '#A78BFA'};" class="h-full rounded-full transition-all duration-500"></div>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>
      `;
    }

    function toggleThoughtBlock(uid) {
      const body = document.getElementById(`thought-${uid}`);
      const chev = document.getElementById(`chev-${uid}`);
      if (body) body.classList.toggle('hidden');
      if (chev) chev.classList.toggle('-rotate-90');
    }

    function formatCodeBlock(uid) {
      const pre = document.getElementById(`pre-${uid}`);
      if (!pre) return;
      const raw = decodeURIComponent(pre.getAttribute('data-raw') || '');
      const formatted = raw
        .replace(/\t/g, '    ')
        .split('\n')
        .map(line => line.replace(/\s+$/, ''))
        .join('\n')
        .replace(/\n{3,}/g, '\n\n');
      pre.setAttribute('data-raw', encodeURIComponent(formatted));
      const showLines = pre.getAttribute('data-lines') === 'true';
      if (showLines) {
        const lines = formatted.split('\n').map((line, idx) =>
          `<span class="select-none text-[#52525B] mr-3 inline-block w-5 text-right">${idx + 1}</span>${highlightCodeSyntax(line)}`
        );
        pre.innerHTML = lines.join('\n');
      } else {
        pre.innerHTML = highlightCodeSyntax(formatted);
      }
      showToast('Formatted code indentation & whitespace');
    }

    function toggleLineNumbers(uid) {
      const pre = document.getElementById(`pre-${uid}`);
      if (!pre) return;
      const raw = decodeURIComponent(pre.getAttribute('data-raw') || '');
      const showLines = pre.getAttribute('data-lines') !== 'true';
      pre.setAttribute('data-lines', String(showLines));

      if (showLines) {
        const lines = raw.split('\n').map((line, idx) =>
          `<span class="select-none text-[#52525B] mr-3 inline-block w-5 text-right">${idx + 1}</span>${highlightCodeSyntax(line)}`
        );
        pre.innerHTML = lines.join('\n');
      } else {
        pre.innerHTML = highlightCodeSyntax(raw);
      }
    }

    function copyCodeBlock(uid, btn) {
      const pre = document.getElementById(`pre-${uid}`);
      if (!pre) return;
      const raw = decodeURIComponent(pre.getAttribute('data-raw') || '');
      copyTextToClipboard(raw);
      if (btn) {
        const prev = btn.textContent;
        btn.textContent = 'Copied!';
        setTimeout(() => { btn.textContent = prev; }, 1500);
      }
      showToast('Code copied to clipboard');
    }

    function copyFastApiSnippet() {
      const el = document.getElementById('fastApiSnippetCode');
      if (el) {
        copyTextToClipboard(el.textContent);
        showToast('Copied FastAPI main.py snippet');
      }
    }

    async function exportWorkspaceData() {
      try {
        const data = await apiRequest('/api/export');
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
        const downloadUrl = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = downloadUrl;
        link.download = 'veda-backup.json';
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(downloadUrl);
        showToast('Workspace and conversation backup exported');
      } catch (error) {
        showToast(`Could not export backup: ${error.message}`);
      }
    }

    let activeSpeech = null;
    let activeSpeechUrl = null;
    async function speakText(text, language = 'auto') {
      if (!state.audio?.piper?.ready) {
        showToast('Configure Piper and a local voice model to enable read aloud');
        return;
      }
      setVoiceActivity('preparing');
      try {
        const response = await fetch('/api/audio/speak', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text, language })
        });
        if (!response.ok) {
          const payload = await response.json().catch(() => null);
          throw new Error(payload?.detail || `Request failed (${response.status})`);
        }
        const audioBlob = await response.blob();
        if (activeSpeech) activeSpeech.pause();
        if (activeSpeechUrl) URL.revokeObjectURL(activeSpeechUrl);
        activeSpeechUrl = URL.createObjectURL(audioBlob);
        activeSpeech = new Audio(activeSpeechUrl);
        activeSpeech.addEventListener('ended', () => {
          if (activeSpeechUrl) URL.revokeObjectURL(activeSpeechUrl);
          activeSpeechUrl = null;
          activeSpeech = null;
          setVoiceActivity(null);
        }, { once: true });
        activeSpeech.addEventListener('error', () => setVoiceActivity(null), { once: true });
        setVoiceActivity('reading');
        await activeSpeech.play();
      } catch (error) {
        setVoiceActivity(null);
        showToast(`Speech playback unavailable: ${error.message}`);
      }
    }

    function copyTextToClipboard(text) {
      const ta = document.createElement('textarea');
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand('copy');
      } catch (e) {}
      document.body.removeChild(ta);
    }

    function openSettingsModal(tabKey = 'provider') {
      closeMenus();
      const modal = document.getElementById('settingsModal');
      modal.classList.remove('hidden');
      switchSettingsTab(tabKey);
    }

    function closeModal(modalId) {
      const el = document.getElementById(modalId);
      if (el) el.classList.add('hidden');
    }

    function switchSettingsTab(tabKey) {
      const panes = {
        general: 'settingsPaneGeneral',
        models: 'settingsPaneModels',
        readiness: 'settingsPaneReadiness',
        provider: 'settingsPaneProvider',
        chat: 'settingsPaneChat',
        fastapi: 'settingsPaneFastapi',
        storage: 'settingsPaneStorage',
        privacy: 'settingsPanePrivacy'
      };
      const tabs = {
        general: 'tabGeneral',
        models: 'tabModels',
        readiness: 'tabReadiness',
        provider: 'tabProvider',
        chat: 'tabChat',
        fastapi: 'tabFastapi',
        storage: 'tabStorage',
        privacy: 'tabPrivacy'
      };

      Object.values(panes).forEach(id => {
        const el = document.getElementById(id);
        if (el) el.classList.add('hidden');
      });
      Object.values(tabs).forEach(id => {
        const el = document.getElementById(id);
        if (el) {
          el.classList.remove('bg-[#24242B]', 'text-white');
          el.classList.add('text-[#9A9AA2]');
        }
      });

      const activePane = document.getElementById(panes[tabKey] || panes.provider);
      const activeTab = document.getElementById(tabs[tabKey] || tabs.provider);
      if (activePane) activePane.classList.remove('hidden');
      if (activeTab) {
        activeTab.classList.add('bg-[#24242B]', 'text-white');
        activeTab.classList.remove('text-[#9A9AA2]');
      }
    }

    let settingsDragOffset = { x: 0, y: 0 };

    function resetSettingsWindowPosition() {
      settingsDragOffset = { x: 0, y: 0 };
      const win = document.getElementById('settingsFloatingWindow');
      if (win) win.style.transform = 'translate(0px, 0px)';
    }

    function initFloatingSettingsDrag() {
      const header = document.getElementById('settingsWindowHeader');
      const win = document.getElementById('settingsFloatingWindow');
      if (!header || !win) return;

      let dragging = false;
      let startX = 0, startY = 0;

      header.addEventListener('mousedown', (e) => {
        if (e.target.closest('button')) return;
        dragging = true;
        startX = e.clientX - settingsDragOffset.x;
        startY = e.clientY - settingsDragOffset.y;
      });

      window.addEventListener('mousemove', (e) => {
        if (!dragging) return;
        const maxOffsetX = Math.max(120, window.innerWidth * 0.35);
        const maxOffsetY = Math.max(80, window.innerHeight * 0.25);
        settingsDragOffset.x = Math.max(-maxOffsetX, Math.min(maxOffsetX, e.clientX - startX));
        settingsDragOffset.y = Math.max(-maxOffsetY, Math.min(maxOffsetY, e.clientY - startY));
        win.style.transform = `translate(${settingsDragOffset.x}px, ${settingsDragOffset.y}px)`;
      });

      window.addEventListener('mouseup', () => {
        dragging = false;
      });
    }

    function selectProviderRadio(mode) {
      state.providerMode = mode;
      const cardLocal = document.getElementById('cardLocalGGUF');
      const cardCloud = document.getElementById('cardCloudAPI');
      const dotLocal = document.getElementById('radioDotLocal');
      const dotCloud = document.getElementById('radioDotCloud');
      const localBox = document.getElementById('localFieldsBox');
      const cloudBox = document.getElementById('cloudFieldsBox');

      if (mode === 'local') {
        cardLocal.className = 'p-4 rounded-2xl border-2 border-[#8B5CF6] bg-[#8B5CF6]/10 cursor-pointer transition flex items-center justify-between gap-3';
        cardCloud.className = 'p-4 rounded-2xl border border-[#2C2C33] bg-[#141417] hover:border-[#3E3E48] cursor-pointer transition flex items-center justify-between gap-3';
        dotLocal.className = 'w-5 h-5 rounded-full border-2 border-[#A78BFA] flex items-center justify-center shrink-0';
        dotLocal.innerHTML = '<div class="w-2.5 h-2.5 rounded-full bg-[#A78BFA]"></div>';
        dotCloud.className = 'w-5 h-5 rounded-full border-2 border-[#52525B] flex items-center justify-center shrink-0';
        dotCloud.innerHTML = '<div class="w-2.5 h-2.5 rounded-full bg-transparent"></div>';
        localBox.classList.remove('hidden');
        cloudBox.classList.add('hidden');
      } else {
        cardCloud.className = 'p-4 rounded-2xl border-2 border-[#8B5CF6] bg-[#8B5CF6]/10 cursor-pointer transition flex items-center justify-between gap-3';
        cardLocal.className = 'p-4 rounded-2xl border border-[#2C2C33] bg-[#141417] hover:border-[#3E3E48] cursor-pointer transition flex items-center justify-between gap-3';
        dotCloud.className = 'w-5 h-5 rounded-full border-2 border-[#A78BFA] flex items-center justify-center shrink-0';
        dotCloud.innerHTML = '<div class="w-2.5 h-2.5 rounded-full bg-[#A78BFA]"></div>';
        dotLocal.className = 'w-5 h-5 rounded-full border-2 border-[#52525B] flex items-center justify-center shrink-0';
        dotLocal.innerHTML = '<div class="w-2.5 h-2.5 rounded-full bg-transparent"></div>';
        cloudBox.classList.remove('hidden');
        localBox.classList.add('hidden');
      }
    }

    function browseLocalGguf() {
      document.getElementById('ggufFileInput')?.click();
    }

    async function handleGgufUpload(event) {
      const file = event.target.files?.[0];
      if (!file) return;
      if (!file.name.toLowerCase().endsWith('.gguf')) {
        showToast('Choose a .gguf model file');
        event.target.value = '';
        return;
      }
      const button = document.getElementById('browseGgufBtn');
      const input = document.getElementById('ggufPathInput');
      const status = document.getElementById('ggufUploadStatus');
      if (button) {
        button.disabled = true;
        button.textContent = 'Copying…';
      }
      if (status) status.textContent = `Copying ${file.name} (${formatBytes(file.size)}) into VEDA. Large models may take a while.`;
      showToast(`Copying ${file.name} (${formatBytes(file.size)}) into VEDA`);
      try {
        const form = new FormData();
        form.append('file', file, file.name);
        const model = await apiRequest('/api/models/import', { method: 'POST', body: form });
        models = [...models.filter(item => item.path !== model.path), model];
        if (input) input.value = model.path;
        renderModelLists();
        if (status) status.textContent = `${model.name} is ready to load (${model.size}).`;
        showToast(`Added ${model.name} to VEDA’s models folder. Select Load to start it.`);
      } catch (error) {
        if (status) status.textContent = `Could not add model: ${error.message}`;
        showToast(`Could not add model: ${error.message}`);
      } finally {
        if (button) {
          button.disabled = false;
          button.textContent = 'Browse';
        }
        event.target.value = '';
      }
    }

    function formatBytes(bytes) {
      if (!Number.isFinite(bytes) || bytes < 1024) return `${bytes || 0} B`;
      if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
      if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
      return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`;
    }

    function saveProviderSettings() {
      if (state.providerMode === 'cloud') {
        state.providerMode = 'local';
        selectProviderRadio('local');
        showToast('Cloud providers are not connected. VEDA currently runs local models only.');
        return;
      }
      updateRuntimeUI();
      closeModal('settingsModal');
      showToast('VEDA settings saved');
    }

    function runModelBenchmark() {
      const btn = document.getElementById('benchmarkBtn');
      btn.disabled = true;
      btn.innerHTML = '<span>Checking local runtime…</span>';
      apiRequest('/api/health').then(result => {
        backendConnected = true;
        state.runtime = result.runtime || state.runtime;
        state.audio = result.audio || state.audio;
        updateRuntimeUI();
        showToast(`Local model runtime: ${state.runtime.ready ? 'ready' : state.runtime.state}`);
      }).catch(error => {
        backendConnected = false;
        updateRuntimeUI();
        showToast(`Local API check failed: ${error.message}`);
      }).finally(() => {
        btn.disabled = false;
        btn.innerHTML = '<span>Check runtime status</span>';
      });
    }

    if (document.readyState === 'loading') {
      window.addEventListener('DOMContentLoaded', initApp);
    } else {
      initApp();
    }

