(function () {
  "use strict";

  function showToast(message) {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = "toast";
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 3400);
  }

  async function apiFetch(url, options = {}) {
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content;
    const res = await fetch(url, {
      headers: {
        "Content-Type": "application/json",
        ...(csrfToken ? { "X-CSRFToken": csrfToken } : {}),
        ...(options.headers || {}),
      },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    return { ok: res.ok, status: res.status, data };
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatChatHtml(str) {
    return escapeHtml(str)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>")
      .replace(/\n/g, "<br>");
  }

  function syncStatsUI(stats) {
    if (!stats) return;
    if (stats.today) {
      const rateEl = document.getElementById("statTodayRate");
      const barEl = document.getElementById("statTodayBar");
      const subEl = document.getElementById("statTodaySub");
      if (rateEl) rateEl.textContent = `${stats.today.rate}%`;
      if (barEl) barEl.style.width = `${stats.today.rate}%`;
      if (subEl) subEl.textContent = `${stats.today.completed} of ${stats.today.total} tasks completed`;
    }
    if (stats.this_week && stats.prev_week) {
      const wkRate = document.getElementById("statWeekRate");
      const wkSub = document.getElementById("statWeekSub");
      if (wkRate) wkRate.textContent = `${stats.this_week.rate}%`;
      if (wkSub) {
        const sign = stats.week_delta >= 0 ? "+" : "";
        wkSub.textContent = `${sign}${stats.week_delta}% vs last week (${stats.prev_week.rate}%)`;
      }
    }
    const streakEl = document.getElementById("statStreak");
    if (streakEl) {
      streakEl.textContent = `${stats.streak} Day${stats.streak === 1 ? "" : "s"}`;
    }
    const totalEl = document.getElementById("statTotalCompleted");
    if (totalEl) {
      totalEl.textContent = `${stats.total_completed} total tasks completed`;
    }
    if (typeof window.updateChartsFromStats === "function") {
      window.updateChartsFromStats(stats);
    }
  }

  // --- Mobile Sidebar Toggle ---
  const mobileMenuBtn = document.getElementById("mobileMenuBtn");
  const sidebar = document.getElementById("sidebar");
  if (mobileMenuBtn && sidebar) {
    mobileMenuBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
    document.addEventListener("click", (e) => {
      if (window.innerWidth <= 820 && sidebar.classList.contains("open")) {
        if (!sidebar.contains(e.target) && !mobileMenuBtn.contains(e.target)) {
          sidebar.classList.remove("open");
        }
      }
    });
  }

  // --- Close Modals via Backdrop or Escape ---
  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.classList.remove("open");
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.querySelectorAll(".modal-backdrop.open").forEach((m) => m.classList.remove("open"));
    }
  });

  // --- Shared Task Completion Toggle ---
  document.addEventListener("click", async (e) => {
    const btn = e.target.closest(".js-toggle-task");
    if (!btn) return;
    const id = btn.dataset.id;
    const current = btn.dataset.status;
    const nextStatus = current === "completed" ? "pending" : "completed";

    const { ok, data } = await apiFetch(`/api/tasks/${id}`, {
      method: "PUT",
      body: JSON.stringify({ status: nextStatus }),
    });
    if (!ok) {
      showToast(data.error || "Could not update task.");
      return;
    }

    btn.dataset.status = nextStatus;
    const row = btn.closest(".task-item");
    if (row) row.classList.toggle("completed", nextStatus === "completed");
    btn.innerHTML =
      nextStatus === "completed"
        ? '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3"><polyline points="20 6 9 17 4 12"/></svg>'
        : "";

    syncStatsUI(data.stats);
    showToast(nextStatus === "completed" ? "Task marked complete!" : "Task reopened.");
    if (document.getElementById("plannerCompletionRate")) {
      window.setTimeout(() => window.location.reload(), 250);
    }
  });

  // --- Dashboard Quick Actions ---
  const dashGenerateBtn = document.getElementById("dashGeneratePlanBtn");
  if (dashGenerateBtn) {
    dashGenerateBtn.addEventListener("click", async () => {
      dashGenerateBtn.disabled = true;
      const { ok, data } = await apiFetch("/api/planner/generate", {
        method: "POST",
        body: JSON.stringify({ replace_pending: false }),
      });
      dashGenerateBtn.disabled = false;
      if (ok) {
        showToast(`${data.adaptation_mode}: Added ${data.tasks.length} tasks!`);
        setTimeout(() => window.location.reload(), 650);
      } else {
        showToast("Could not generate schedule.");
      }
    });
  }

  const dashChatForm = document.getElementById("dashChatForm");
  if (dashChatForm) {
    dashChatForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const input = document.getElementById("dashChatInput");
      const historyBox = document.getElementById("dashChatHistory");
      const text = input.value.trim();
      if (!text) return;

      const userDiv = document.createElement("div");
      userDiv.className = "chat-bubble user";
      userDiv.style.cssText = "max-width:92%;padding:10px 14px;font-size:0.86rem;";
      userDiv.innerHTML = formatChatHtml(text);
      historyBox.appendChild(userDiv);
      input.value = "";
      historyBox.scrollTop = historyBox.scrollHeight;

      const { ok, data } = await apiFetch("/api/chat", {
        method: "POST",
        body: JSON.stringify({ message: text }),
      });
      if (ok) {
        const aiDiv = document.createElement("div");
        aiDiv.className = "chat-bubble assistant";
        aiDiv.style.cssText = "max-width:92%;padding:10px 14px;font-size:0.86rem;";
        aiDiv.innerHTML = formatChatHtml(data.assistant_message.content);
        historyBox.appendChild(aiDiv);
        historyBox.scrollTop = historyBox.scrollHeight;
        if (data.memory_event && data.memory_event.status === "saved") {
          showToast("Saved new preference/goal to memory!");
        }
      }
    });
  }

  // --- Full Chat Page ---
  const chatForm = document.getElementById("chatForm");
  const chatMessages = document.getElementById("chatMessages");
  const chatInput = document.getElementById("chatInput");
  let pendingSensitiveCandidate = null;

  function appendChatBubble(role, content, usedMemories = []) {
    if (!chatMessages) return;
    const bubble = document.createElement("div");
    bubble.className = `chat-bubble ${role}`;
    const textEl = document.createElement("div");
    textEl.className = "chat-text";
    textEl.innerHTML = formatChatHtml(content);
    bubble.appendChild(textEl);

    if (role === "assistant" && usedMemories.length > 0) {
      const memWrap = document.createElement("div");
      memWrap.className = "used-memories";
      usedMemories.forEach((m) => {
        const chip = document.createElement("span");
        chip.className = "memory-chip";
        chip.title = m.content;
        const short = m.content.length > 42 ? m.content.slice(0, 42) + "..." : m.content;
        chip.textContent = `Used ${m.category}: ${short}`;
        memWrap.appendChild(chip);
      });
      bubble.appendChild(memWrap);
    }

    chatMessages.appendChild(bubble);
    chatMessages.scrollTop = chatMessages.scrollHeight;
  }

  // --- Optional browser voice controls ---
  const voiceInputBtn = document.getElementById("voiceInputBtn");
  const voiceState = document.getElementById("voiceState");
  const voiceStateText = document.getElementById("voiceStateText");
  const voiceWave = document.getElementById("voiceWave");
  const voiceOutputToggle = document.getElementById("voiceOutputToggle");
  const voiceSelect = document.getElementById("voiceSelect");
  const voicePlayBtn = document.getElementById("voicePlayBtn");
  const voicePauseBtn = document.getElementById("voicePauseBtn");
  const voiceStopBtn = document.getElementById("voiceStopBtn");
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const speechSupported = typeof window.speechSynthesis !== "undefined"
    && typeof window.SpeechSynthesisUtterance !== "undefined";
  let recognition = null;
  let recognitionBaseText = "";
  let listening = false;
  let latestAssistantText = "";
  let availableVoices = [];

  function setVoiceState(state, label) {
    if (voiceState) voiceState.dataset.state = state;
    if (voiceStateText) voiceStateText.textContent = label;
    if (voiceWave) voiceWave.classList.toggle("active", state === "listening");
  }

  function updateVoiceControls() {
    const canSpeak = speechSupported && Boolean(latestAssistantText);
    if (voicePlayBtn) voicePlayBtn.disabled = !canSpeak;
    if (voicePauseBtn) voicePauseBtn.disabled = !speechSupported;
    if (voiceStopBtn) voiceStopBtn.disabled = !speechSupported;
    if (voiceSelect) voiceSelect.disabled = !speechSupported;
  }

  function populateVoices() {
    if (!speechSupported || !voiceSelect) return;
    availableVoices = window.speechSynthesis.getVoices();
    const savedVoice = window.localStorage.getItem("personaai.voiceName") || "";
    voiceSelect.innerHTML = '<option value="">System voice</option>';
    availableVoices.forEach((voice) => {
      const option = document.createElement("option");
      option.value = voice.name;
      option.textContent = `${voice.name} (${voice.lang})`;
      option.selected = voice.name === savedVoice;
      voiceSelect.appendChild(option);
    });
    updateVoiceControls();
  }

  function stopSpeaking() {
    if (!speechSupported) return;
    window.speechSynthesis.cancel();
    setVoiceState("ready", "Voice ready");
    updateVoiceControls();
  }

  function speakLatestResponse() {
    if (!speechSupported || !latestAssistantText) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(
      latestAssistantText.replace(/[*_#`]/g, "").replace(/\n+/g, ". ")
    );
    const selectedVoice = availableVoices.find((voice) => voice.name === voiceSelect?.value);
    if (selectedVoice) utterance.voice = selectedVoice;
    utterance.onstart = () => setVoiceState("speaking", "Speaking");
    utterance.onend = () => setVoiceState("ready", "Voice ready");
    utterance.onerror = () => setVoiceState("ready", "Voice output unavailable");
    window.speechSynthesis.speak(utterance);
  }

  if (voiceInputBtn) {
    if (!SpeechRecognition) {
      voiceInputBtn.disabled = true;
      voiceInputBtn.title = "Voice input is not supported in this browser";
      setVoiceState("unavailable", "Voice input unavailable in this browser");
    } else {
      recognition = new SpeechRecognition();
      recognition.continuous = false;
      recognition.interimResults = true;
      recognition.lang = document.documentElement.lang || navigator.language || "en-US";

      recognition.onstart = () => {
        listening = true;
        voiceInputBtn.classList.add("listening");
        voiceInputBtn.setAttribute("aria-pressed", "true");
        setVoiceState("listening", "Listening… speak now");
      };
      recognition.onresult = (event) => {
        let transcript = "";
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
          transcript += event.results[index][0].transcript;
        }
        if (chatInput) chatInput.value = [recognitionBaseText, transcript.trim()].filter(Boolean).join(" ");
      };
      recognition.onerror = (event) => {
        const messages = {
          "not-allowed": "Microphone permission was denied. You can enable it in browser settings.",
          "audio-capture": "No microphone was detected.",
          "no-speech": "No speech detected. Try again when you are ready.",
        };
        setVoiceState("error", messages[event.error] || "Voice input could not start");
        if (event.error !== "aborted") showToast(messages[event.error] || "Voice input could not start.");
      };
      recognition.onend = () => {
        listening = false;
        voiceInputBtn.classList.remove("listening");
        voiceInputBtn.setAttribute("aria-pressed", "false");
        setVoiceState("ready", "Voice ready — review your text before sending");
      };
      voiceInputBtn.addEventListener("click", () => {
        if (listening) {
          recognition.stop();
          return;
        }
        recognitionBaseText = chatInput ? chatInput.value.trim() : "";
        try {
          recognition.start();
        } catch (error) {
          setVoiceState("error", "Voice input could not start");
        }
      });
    }
  }

  if (voiceOutputToggle) {
    voiceOutputToggle.checked = window.localStorage.getItem("personaai.voiceOutput") === "true";
    voiceOutputToggle.addEventListener("change", () => {
      window.localStorage.setItem("personaai.voiceOutput", String(voiceOutputToggle.checked));
      if (!voiceOutputToggle.checked) stopSpeaking();
      showToast(voiceOutputToggle.checked ? "Voice output enabled." : "Voice output disabled.");
    });
  }
  if (speechSupported) {
    window.speechSynthesis.onvoiceschanged = populateVoices;
    populateVoices();
  } else {
    setVoiceState("unavailable", "Voice output unavailable in this browser");
  }
  if (voiceSelect) {
    voiceSelect.addEventListener("change", () => {
      window.localStorage.setItem("personaai.voiceName", voiceSelect.value);
    });
  }
  if (voicePlayBtn) voicePlayBtn.addEventListener("click", speakLatestResponse);
  if (voicePauseBtn) voicePauseBtn.addEventListener("click", () => {
    if (!speechSupported) return;
    if (window.speechSynthesis.paused) window.speechSynthesis.resume();
    else if (window.speechSynthesis.speaking) window.speechSynthesis.pause();
  });
  if (voiceStopBtn) voiceStopBtn.addEventListener("click", stopSpeaking);
  updateVoiceControls();

  const voiceGuideBtn = document.getElementById("voiceGuideBtn");
  if (voiceGuideBtn) {
    if (!speechSupported) {
      voiceGuideBtn.disabled = true;
      voiceGuideBtn.title = "Voice guidance is not supported in this browser";
    } else {
      voiceGuideBtn.addEventListener("click", () => {
        const guideText = voiceGuideBtn.dataset.guide || "Welcome to StudyMate-AI. Use the navigation to explore your assistant.";
        window.speechSynthesis.cancel();
        const guide = new SpeechSynthesisUtterance(guideText);
        const savedVoice = window.localStorage.getItem("personaai.voiceName") || "";
        const selectedVoice = availableVoices.find((voice) => voice.name === savedVoice);
        if (selectedVoice) guide.voice = selectedVoice;
        guide.onstart = () => {
          voiceGuideBtn.classList.add("speaking");
          voiceGuideBtn.innerHTML = "<span class=\"voice-guide-icon\">●</span> Speaking guide";
        };
        guide.onend = () => {
          voiceGuideBtn.classList.remove("speaking");
          voiceGuideBtn.innerHTML = "<span class=\"voice-guide-icon\">◉</span> Voice Guide";
        };
        guide.onerror = () => {
          voiceGuideBtn.classList.remove("speaking");
          voiceGuideBtn.textContent = "Voice Guide";
          showToast("Voice guidance could not start.");
        };
        window.speechSynthesis.speak(guide);
      });
    }
  }

  if (chatForm && chatInput) {
    if (chatMessages) chatMessages.scrollTop = chatMessages.scrollHeight;

    document.querySelectorAll(".js-prompt-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        chatInput.value = chip.textContent;
        chatForm.dispatchEvent(new Event("submit"));
      });
    });

    chatForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const message = chatInput.value.trim();
      if (!message) return;

      appendChatBubble("user", message);
      chatInput.value = "";
      const sendBtn = document.getElementById("chatSendBtn");
      if (sendBtn) sendBtn.disabled = true;
      setVoiceState("processing", "Processing your message…");

      const { ok, data } = await apiFetch("/api/chat", {
        method: "POST",
        body: JSON.stringify({ message }),
      });
      if (sendBtn) sendBtn.disabled = false;

      if (!ok) {
        setVoiceState("error", "Could not process message");
        showToast(data.error || "Chat request failed.");
        return;
      }

      if (data.privacy_notice) {
        showToast(data.privacy_notice);
      }

      appendChatBubble(
        "assistant",
        data.assistant_message.content,
        data.assistant_message.used_memories || []
      );
      latestAssistantText = data.assistant_message.content;
      updateVoiceControls();
      if (voiceOutputToggle?.checked && speechSupported) speakLatestResponse();
      else setVoiceState("ready", "Voice ready");

      if (data.memory_event) {
        if (data.memory_event.status === "saved") {
          showToast(`New ${data.memory_event.memory.category} saved to Memory!`);
        } else if (data.memory_event.status === "permission_required") {
          pendingSensitiveCandidate = data.memory_event.candidate;
          const modal = document.getElementById("sensitivePermissionModal");
          const reasonEl = document.getElementById("sensitiveReasonText");
          const prevEl = document.getElementById("sensitiveContentPreview");
          if (modal && reasonEl && prevEl) {
            reasonEl.textContent = `StudyMate-AI detected ${data.memory_event.reason} and paused saving it. Do you want to store this memory?`;
            prevEl.textContent = pendingSensitiveCandidate.content;
            modal.classList.add("open");
          }
        }
      }
    });

    const clearChatBtn = document.getElementById("clearChatBtn");
    if (clearChatBtn) {
      clearChatBtn.addEventListener("click", async () => {
        const { ok } = await apiFetch("/api/chat/clear", { method: "POST" });
        if (ok) {
          chatMessages.innerHTML =
            '<div class="chat-bubble assistant">Chat history cleared. Your long-term SQLite memories are still intact!</div>';
          showToast("Chat history cleared.");
        }
      });
    }

    const denySensBtn = document.getElementById("denySensitiveBtn");
    const allowSensBtn = document.getElementById("allowSensitiveBtn");
    const sensModal = document.getElementById("sensitivePermissionModal");
    if (denySensBtn && sensModal) {
      denySensBtn.addEventListener("click", () => {
        pendingSensitiveCandidate = null;
        sensModal.classList.remove("open");
        showToast("Sensitive detail was not saved.");
      });
    }
    if (allowSensBtn && sensModal) {
      allowSensBtn.addEventListener("click", async () => {
        if (!pendingSensitiveCandidate) return;
        const { ok } = await apiFetch("/api/memories", {
          method: "POST",
          body: JSON.stringify({
            ...pendingSensitiveCandidate,
            source: "chat",
            confirm_sensitive: true,
          }),
        });
        sensModal.classList.remove("open");
        pendingSensitiveCandidate = null;
        if (ok) showToast("Saved with your explicit permission.");
      });
    }
  }

  // --- My Memory Dashboard ---
  const memoryGrid = document.getElementById("memoryGrid");
  const memoryModal = document.getElementById("memoryModal");
  const memoryForm = document.getElementById("memoryForm");
  let activeMemCategory = "all";

  function updateMemoryTabCounts(counts) {
    if (!counts) return;
    const labels = {
      all: "All",
      goal: "Goals",
      preference: "Preferences",
      habit: "Habits",
      progress: "Progress",
      context: "Context",
    };
    document.querySelectorAll("#memoryFilterTabs .filter-tab").forEach((tab) => {
      const cat = tab.dataset.cat;
      if (cat in counts && labels[cat]) {
        tab.textContent = `${labels[cat]} (${counts[cat]})`;
      }
    });
  }

  async function refreshMemoryGrid() {
    if (!memoryGrid) return;
    const q = (document.getElementById("memorySearchInput")?.value || "").trim();
    const { ok, data } = await apiFetch(
      `/api/memories?category=${encodeURIComponent(activeMemCategory)}&q=${encodeURIComponent(q)}`
    );
    if (!ok) return;

    updateMemoryTabCounts(data.counts);

    if (!data.memories.length) {
      memoryGrid.innerHTML = '<div class="card"><p style="color:var(--text-secondary);">No matching memories found.</p></div>';
      return;
    }

    memoryGrid.innerHTML = data.memories
      .map(
        (m) => `
      <article class="card memory-card" data-id="${m.id}" data-category="${escapeHtml(m.category)}">
        <div>
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
            <span class="badge badge-${escapeHtml(m.category)}">${escapeHtml(m.category)}</span>
            <span style="font-size:0.75rem;color:var(--text-muted);">Importance: ${m.importance}/5 • ${escapeHtml(m.source)}</span>
          </div>
          <p class="memory-content">${escapeHtml(m.content)}</p>
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;padding-top:10px;border-top:1px solid var(--border-subtle);">
          <span style="font-size:0.74rem;color:var(--text-muted);">${escapeHtml((m.updated_at || "").slice(0, 10))}</span>
          <div style="display:flex;gap:8px;">
            <button type="button" class="btn btn-secondary btn-sm js-edit-memory"
              data-id="${m.id}"
              data-category="${escapeHtml(m.category)}"
              data-importance="${m.importance}"
              data-content="${escapeHtml(m.content)}">Edit</button>
            <button type="button" class="btn btn-danger btn-sm js-delete-memory" data-id="${m.id}">Delete</button>
          </div>
        </div>
      </article>`
      )
      .join("");
  }

  if (memoryGrid) {
    document.querySelectorAll("#memoryFilterTabs .filter-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll("#memoryFilterTabs .filter-tab").forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");
        activeMemCategory = tab.dataset.cat;
        refreshMemoryGrid();
      });
    });

    const searchInput = document.getElementById("memorySearchInput");
    if (searchInput) {
      searchInput.addEventListener("input", () => refreshMemoryGrid());
    }

    const openAddMemoryBtn = document.getElementById("openAddMemoryBtn");
    const closeMemoryModalBtn = document.getElementById("closeMemoryModalBtn");

    if (openAddMemoryBtn && memoryModal) {
      openAddMemoryBtn.addEventListener("click", () => {
        document.getElementById("memoryModalTitle").textContent = "Add New Memory";
        document.getElementById("memoryIdField").value = "";
        document.getElementById("memoryCategoryField").value = "goal";
        document.getElementById("memoryImportanceField").value = "3";
        document.getElementById("memoryContentField").value = "";
        memoryModal.classList.add("open");
      });
    }

    if (closeMemoryModalBtn && memoryModal) {
      closeMemoryModalBtn.addEventListener("click", () => memoryModal.classList.remove("open"));
    }

    document.addEventListener("click", async (e) => {
      const editBtn = e.target.closest(".js-edit-memory");
      if (editBtn && memoryModal) {
        document.getElementById("memoryModalTitle").textContent = "Edit Memory";
        document.getElementById("memoryIdField").value = editBtn.dataset.id;
        document.getElementById("memoryCategoryField").value = editBtn.dataset.category;
        document.getElementById("memoryImportanceField").value = editBtn.dataset.importance;
        document.getElementById("memoryContentField").value = editBtn.dataset.content;
        memoryModal.classList.add("open");
        return;
      }

      const delBtn = e.target.closest(".js-delete-memory");
      if (delBtn) {
        const id = delBtn.dataset.id;
        const { ok } = await apiFetch(`/api/memories/${id}`, { method: "DELETE" });
        if (ok) {
          showToast("Memory deleted.");
          refreshMemoryGrid();
        }
      }
    });

    if (memoryForm) {
      memoryForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const id = document.getElementById("memoryIdField").value;
        const payload = {
          category: document.getElementById("memoryCategoryField").value,
          importance: Number(document.getElementById("memoryImportanceField").value),
          content: document.getElementById("memoryContentField").value.trim(),
        };

        const url = id ? `/api/memories/${id}` : "/api/memories";
        const method = id ? "PUT" : "POST";
        let res = await apiFetch(url, { method, body: JSON.stringify(payload) });

        if (res.status === 409 && res.data.requires_permission) {
          const allow = window.confirm(
            `Privacy Shield: ${res.data.message}\n\nClick OK to grant permission to save it.`
          );
          if (!allow) return;
          res = await apiFetch(url, {
            method,
            body: JSON.stringify({ ...payload, confirm_sensitive: true }),
          });
        }

        if (res.ok) {
          memoryModal.classList.remove("open");
          showToast(id ? "Memory updated!" : "Memory saved!");
          refreshMemoryGrid();
        } else {
          showToast(res.data.error || "Could not save memory.");
        }
      });
    }
  }

  // --- Daily Planner Page ---
  const plannerDatePicker = document.getElementById("plannerDatePicker");
  if (plannerDatePicker) {
    plannerDatePicker.addEventListener("change", () => {
      window.location.href = `/planner?date=${encodeURIComponent(plannerDatePicker.value)}`;
    });
  }

  const generateScheduleBtn = document.getElementById("generateScheduleBtn");
  if (generateScheduleBtn) {
    generateScheduleBtn.addEventListener("click", async () => {
      generateScheduleBtn.disabled = true;
      const { ok, data } = await apiFetch("/api/planner/generate", {
        method: "POST",
        body: JSON.stringify({
          date: window.PLANNER_SELECTED_DATE,
          replace_pending: false,
        }),
      });
      generateScheduleBtn.disabled = false;
      if (ok) {
        const banner = document.getElementById("adaptationBanner");
        if (banner) {
          banner.style.display = "block";
          banner.textContent = `${data.adaptation_mode}: ${data.adaptation_note}`;
        }
        showToast("Personalized schedule generated!");
        setTimeout(() => window.location.reload(), 900);
      }
    });
  }

  const taskModal = document.getElementById("taskModal");
  const taskForm = document.getElementById("taskForm");
  const openAddTaskBtn = document.getElementById("openAddTaskBtn");
  const closeTaskModalBtn = document.getElementById("closeTaskModalBtn");

  if (openAddTaskBtn && taskModal) {
    openAddTaskBtn.addEventListener("click", () => {
      document.getElementById("taskModalTitle").textContent = "Add New Task";
      document.getElementById("taskIdField").value = "";
      document.getElementById("taskTitleField").value = "";
      document.getElementById("taskDescField").value = "";
      document.getElementById("taskTimeField").value = "09:00 AM";
      document.getElementById("taskDurationField").value = "45";
      document.getElementById("taskPriorityField").value = "medium";
      document.getElementById("taskCategoryField").value = "focus";
      taskModal.classList.add("open");
    });
  }
  if (closeTaskModalBtn && taskModal) {
    closeTaskModalBtn.addEventListener("click", () => taskModal.classList.remove("open"));
  }

  document.addEventListener("click", async (e) => {
    const editBtn = e.target.closest(".js-edit-task");
    if (editBtn && taskModal) {
      document.getElementById("taskModalTitle").textContent = "Edit Task";
      document.getElementById("taskIdField").value = editBtn.dataset.id;
      document.getElementById("taskTitleField").value = editBtn.dataset.title;
      document.getElementById("taskDescField").value = editBtn.dataset.description || "";
      document.getElementById("taskTimeField").value = editBtn.dataset.time;
      document.getElementById("taskDurationField").value = editBtn.dataset.duration;
      document.getElementById("taskPriorityField").value = editBtn.dataset.priority;
      document.getElementById("taskCategoryField").value = editBtn.dataset.category;
      taskModal.classList.add("open");
      return;
    }

    const delBtn = e.target.closest(".js-delete-task");
    if (delBtn) {
      const id = delBtn.dataset.id;
      const { ok, data } = await apiFetch(`/api/tasks/${id}`, { method: "DELETE" });
      if (ok) {
        const row = delBtn.closest(".task-item");
        if (row) row.remove();
        const badge = document.getElementById("plannerCountBadge");
        const remaining = document.querySelectorAll("#plannerTaskList .task-item").length;
        if (badge) badge.textContent = `${remaining} tasks`;
        syncStatsUI(data.stats);
        showToast("Task deleted.");
      }
    }
  });

  if (taskForm && taskModal) {
    taskForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = document.getElementById("taskIdField").value;
      const payload = {
        title: document.getElementById("taskTitleField").value.trim(),
        description: document.getElementById("taskDescField").value.trim(),
        time_slot: document.getElementById("taskTimeField").value.trim(),
        duration_mins: Number(document.getElementById("taskDurationField").value),
        priority: document.getElementById("taskPriorityField").value,
        category: document.getElementById("taskCategoryField").value,
        task_date: window.PLANNER_SELECTED_DATE,
      };
      const url = id ? `/api/tasks/${id}` : "/api/tasks";
      const method = id ? "PUT" : "POST";
      const { ok, data } = await apiFetch(url, { method, body: JSON.stringify(payload) });
      if (ok) {
        taskModal.classList.remove("open");
        showToast(id ? "Task updated!" : "Task added!");
        setTimeout(() => window.location.reload(), 400);
      } else {
        showToast(data.error || "Could not save task.");
      }
    });
  }

  // --- Progress Page: Adapt Tomorrow's Plan ---
  const adaptTomorrowBtn = document.getElementById("adaptTomorrowBtn");
  if (adaptTomorrowBtn) {
    adaptTomorrowBtn.addEventListener("click", async () => {
      adaptTomorrowBtn.disabled = true;
      const { ok, data } = await apiFetch("/api/planner/generate", {
        method: "POST",
        body: JSON.stringify({
          date: window.TOMORROW_ISO,
          replace_pending: true,
        }),
      });
      adaptTomorrowBtn.disabled = false;
      if (ok) {
        const banner = document.getElementById("adaptResultBanner");
        if (banner) {
          banner.style.display = "block";
          banner.innerHTML = `<strong>${escapeHtml(data.adaptation_mode)}:</strong> ${escapeHtml(data.adaptation_note)} <a href="/planner?date=${encodeURIComponent(window.TOMORROW_ISO)}" style="text-decoration:underline;margin-left:6px;">View Tomorrow's Plan →</a>`;
        }
        showToast("Tomorrow's adaptive plan created!");
      }
    });
  }
})();
