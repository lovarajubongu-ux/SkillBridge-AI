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
  chatForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const textarea = document.getElementById("chat-message");
    const log = document.getElementById("chat-log");
    const button = chatForm.querySelector("button");
    const message = textarea.value.trim();
    if (!message) return;
    const requestPayload = { message };
    if (chatForm.dataset.conversationId) {
      requestPayload.conversation_id = chatForm.dataset.conversationId;
    }
    appendMessage(log, message, "user");
    textarea.value = "";
    button.disabled = true;
    const pending = appendMessage(log, "Thinking…", "assistant");
    try {
      const response = await fetch(`/api/ai/${chatForm.closest("[data-agent]").dataset.agent}`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, "Accept": "application/json" },
        body: JSON.stringify(requestPayload),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.message || "The request could not be completed.");
      if (result.conversation_id) {
        chatForm.dataset.conversationId = String(result.conversation_id);
      }
      const modeLabel = result.mode === "demo" ? "DEMO MODE · " : result.mode === "local" ? "LOCAL AI · " : "";
      pending.textContent = `${modeLabel}${result.answer}`;
    } catch (error) {
      pending.textContent = error.message;
      pending.classList.add("request-error");
    } finally {
      button.disabled = false;
      textarea.focus();
    }
  });
});

function appendMessage(container, text, role) {
  const element = document.createElement("div");
  element.className = `chat-message ${role}`;
  element.textContent = text;
  container.append(element);
  element.scrollIntoView({ block: "nearest", behavior: "smooth" });
  return element;
}
