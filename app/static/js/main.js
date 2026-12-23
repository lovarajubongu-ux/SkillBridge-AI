document.addEventListener("DOMContentLoaded", () => {
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content;
  const sidebar = document.getElementById("sidebar");
  document.querySelectorAll("[data-sidebar-toggle]").forEach((toggle) => {
    toggle.addEventListener("click", () => {
      sidebar?.classList.toggle("open");
    });
  });
  document.addEventListener("click", (event) => {
    if (sidebar?.classList.contains("open") && !sidebar.contains(event.target) &&
        !event.target.closest("[data-sidebar-toggle]")) {
      sidebar.classList.remove("open");
    }
  });

  document.querySelectorAll(".roadmap-toggle").forEach((checkbox) => {
    checkbox.addEventListener("change", async () => {
      checkbox.disabled = true;
      try {
        const response = await fetch(checkbox.dataset.url, {
          method: "POST",
          headers: { "X-CSRFToken": csrf, "Accept": "application/json" },
        });
        if (!response.ok) throw new Error("Could not save your roadmap progress.");
        const result = await response.json();
        checkbox.checked = result.completed;
        checkbox.closest(".roadmap-item")?.classList.toggle("completed", result.completed);
      } catch (error) {
        checkbox.checked = !checkbox.checked;
        window.alert(error.message);
      } finally {
        checkbox.disabled = false;
      }
    });
  });

  const chatForm = document.getElementById("ai-chat-form");
  const chatPanel = chatForm?.closest("[data-agent]");
  const agent = chatPanel?.dataset.agent;
  const chatLog = document.getElementById("chat-log");
  const conversationSelect = document.getElementById("chat-conversation-select");

  const loadConversation = async (conversationId) => {
    chatForm.dataset.conversationId = conversationId || "";
    chatLog.replaceChildren();
    if (!conversationId) return;
    const response = await fetch(
      `/api/ai/${encodeURIComponent(agent)}/conversations/${encodeURIComponent(conversationId)}`,
      { headers: { Accept: "application/json" } }
    );
    const result = await response.json();
    if (!response.ok) throw new Error(result.message || "Could not load this conversation.");
    result.messages.forEach((message) => appendMessage(chatLog, message.content, message.role));
  };

  if (chatForm && conversationSelect) {
    conversationSelect.addEventListener("change", async () => {
      try {
        await loadConversation(conversationSelect.value);
      } catch (error) {
        appendMessage(chatLog, error.message, "assistant request-error");
      }
    });
    fetch(`/api/ai/${encodeURIComponent(agent)}/conversations`, {
      headers: { Accept: "application/json" },
    }).then(async (response) => {
      const result = await response.json();
      if (!response.ok) throw new Error(result.message || "Could not load conversation history.");
      result.conversations.forEach((conversation) => {
        conversationSelect.add(new Option(conversation.title, String(conversation.id)));
      });
      if (result.conversations.length) {
        conversationSelect.value = String(result.conversations[0].id);
        await loadConversation(conversationSelect.value);
      }
    }).catch((error) => {
      appendMessage(chatLog, error.message, "assistant request-error");
    });
  }

  chatForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const textarea = document.getElementById("chat-message");
    const button = chatForm.querySelector("button");
    if (button.disabled) return;
    const message = textarea.value.trim();
    if (!message) return;
    const requestPayload = { message };
    if (chatForm.dataset.conversationId) {
      requestPayload.conversation_id = chatForm.dataset.conversationId;
    }
    appendMessage(chatLog, message, "user");
    textarea.value = "";
    button.disabled = true;
    textarea.disabled = true;
    const pending = appendMessage(chatLog, "Thinking…", "assistant");
    try {
      const endpoint = {
        tutor: "/api/agents/tutor/chat",
        career: "/api/agents/career/recommend",
        placement: "/api/agents/placement/generate",
      }[agent] || `/api/ai/${encodeURIComponent(agent)}`;
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "Accept": "application/json" },
        body: JSON.stringify(requestPayload),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.message || "The request could not be completed.");
      if (result.conversation_id) {
        chatForm.dataset.conversationId = String(result.conversation_id);
      }
      const modeLabel = result.mode === "local" ? "LOCAL AI · " : "";
      pending.textContent = `${modeLabel}${result.answer}`;
    } catch (error) {
      pending.textContent = error.message;
      pending.classList.add("request-error");
    } finally {
      button.disabled = false;
      textarea.disabled = false;
      textarea.focus();
    }
  });

  const skillAnalysisButton = document.getElementById("run-skill-analysis");
  skillAnalysisButton?.addEventListener("click", async () => {
    const result = document.getElementById("skill-analysis-result");
    skillAnalysisButton.disabled = true;
    result.classList.remove("request-error");
    result.textContent = "Analyzing your skill gaps…";
    try {
      const response = await fetch("/api/agents/skills/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "Accept": "application/json" },
        body: JSON.stringify({ career: skillAnalysisButton.dataset.career }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.message || "Skill analysis could not be completed.");
      result.textContent = `${payload.readiness.score}% readiness. ${payload.answer}`;
    } catch (error) {
      result.textContent = error.message;
      result.classList.add("request-error");
    } finally {
      skillAnalysisButton.disabled = false;
    }
  });

  const roadmapForm = document.getElementById("roadmap-generate-form");
  roadmapForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = roadmapForm.querySelector("button");
    const status = document.getElementById("roadmap-generation-status");
    if (button.disabled) return;
    button.disabled = true;
    status.textContent = "Generating and saving your personalized roadmap…";
    try {
      const response = await fetch("/api/agents/roadmap/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "Accept": "application/json" },
        body: JSON.stringify({ title: roadmapForm.querySelector('[name="title"]').value }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.message || "Roadmap generation failed.");
      status.textContent = "Roadmap saved. Refreshing your learning path…";
      window.location.reload();
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
  });

  const codingAssist = document.getElementById("coding-assist");
  codingAssist?.addEventListener("click", async () => {
    const result = document.getElementById("coding-assist-result");
    const code = document.getElementById("coding-source").value;
    if (!code.trim()) {
      result.textContent = "Write some code first.";
      return;
    }
    codingAssist.disabled = true;
    result.classList.remove("request-error");
    result.textContent = "Reviewing your code… The server will not execute it.";
    try {
      const response = await fetch("/api/agents/coding/assist", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "Accept": "application/json" },
        body: JSON.stringify({
          language: document.getElementById("language").value,
          code,
          task: "debug",
          message: "Explain the solution, identify possible issues, and suggest tests. Do not execute it.",
        }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.message || "Code assistance failed.");
      result.textContent = payload.answer;
    } catch (error) {
      result.textContent = error.message;
      result.classList.add("request-error");
    } finally {
      codingAssist.disabled = false;
    }
  });

  const interviewStartForm = document.getElementById("interview-start-form");
  const interviewContent = document.getElementById("interview-session-content");
  interviewStartForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = interviewStartForm.querySelector("button");
    if (button.disabled) return;
    button.disabled = true;
    interviewContent.classList.remove("request-error");
    interviewContent.textContent = "Generating an interview question…";
    try {
      const response = await fetch("/api/agents/interview/start", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "Accept": "application/json" },
        body: JSON.stringify({
          interview_type: interviewStartForm.querySelector('[name="interview_type"]').value,
        }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.message || "Could not start the interview.");
      showInterviewQuestion(interviewContent, payload.interview);
    } catch (error) {
      interviewContent.textContent = error.message;
      interviewContent.classList.add("request-error");
    } finally {
      button.disabled = false;
    }
  });

  interviewContent?.addEventListener("submit", async (event) => {
    const form = event.target.closest("[data-interview-question]");
    if (!form) return;
    event.preventDefault();
    const answer = form.elements.answer.value.trim();
    const button = form.querySelector("button");
    if (!answer || button.disabled) return;
    button.disabled = true;
    const status = form.querySelector("[data-interview-status]");
    status.textContent = "Evaluating your answer…";
    try {
      const response = await fetch("/api/agents/interview/evaluate", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "Accept": "application/json" },
        body: JSON.stringify({ question_id: form.dataset.interviewQuestion, answer }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.message || "Feedback could not be generated.");
      interviewContent.replaceChildren();
      const heading = document.createElement("span");
      heading.className = "eyebrow";
      heading.textContent = "COACHING FEEDBACK";
      const feedback = document.createElement("p");
      feedback.textContent = payload.feedback;
      interviewContent.append(heading, feedback);
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
  });

  const resumeForm = document.getElementById("resume-analyze-form");
  resumeForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = resumeForm.querySelector("button");
    const result = document.getElementById("resume-analysis-result");
    if (button.disabled) return;
    button.disabled = true;
    result.classList.remove("request-error");
    result.textContent = "Extracting and analyzing your resume…";
    try {
      const response = await fetch("/api/agents/resume/analyze", {
        method: "POST",
        headers: { "X-CSRFToken": csrf, "Accept": "application/json" },
        body: new FormData(resumeForm),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.message || "Resume analysis failed.");
      result.textContent = payload.analysis;
    } catch (error) {
      result.textContent = error.message;
      result.classList.add("request-error");
    } finally {
      button.disabled = false;
    }
  });
});

function showInterviewQuestion(container, interview) {
  container.replaceChildren();
  const label = document.createElement("span");
  label.className = "eyebrow";
  label.textContent = "PRACTICE QUESTION";
  const question = document.createElement("h3");
  question.className = "interview-question";
  question.textContent = interview.question;
  const form = document.createElement("form");
  form.dataset.interviewQuestion = String(interview.question_id);
  const answer = document.createElement("textarea");
  answer.className = "form-control";
  answer.name = "answer";
  answer.rows = 6;
  answer.maxLength = 5000;
  answer.required = true;
  answer.placeholder = "Structure your answer clearly. Include a specific example where possible.";
  const button = document.createElement("button");
  button.className = "btn btn-primary mt-3";
  button.type = "submit";
  button.textContent = "Get coaching feedback";
  const status = document.createElement("p");
  status.className = "form-note mt-2";
  status.dataset.interviewStatus = "";
  status.setAttribute("aria-live", "polite");
  form.append(answer, button, status);
  container.append(label, question, form);
}

function appendMessage(container, text, role) {
  const element = document.createElement("div");
  element.className = `chat-message ${role}`;
  element.textContent = text;
  container.append(element);
  element.scrollIntoView({ block: "nearest", behavior: "smooth" });
  return element;
}
