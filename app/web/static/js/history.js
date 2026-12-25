"use strict";

// 历史会话列表、分页和历史消息加载。
function displayHistory(items, replace) {
  if (replace) conversationList.replaceChildren();

  for (const item of items) {
    if (Array.from(conversationList.querySelectorAll(".conversation-item")).some(
      (button) => button.dataset.id === item.id
    )) continue;

    const button = document.createElement("button");
    button.type = "button";
    button.className = "conversation-item";
    button.dataset.id = item.id;
    button.disabled = busy;

    const row = document.createElement("div");
    row.className = "conversation-row";

    const title = document.createElement("span");
    title.className = "conversation-title";
    title.textContent = item.title || "新对话";
    button.title = title.textContent;

    const time = document.createElement("span");
    time.className = "conversation-time";
    const date = new Date(item.updated_at);

    time.textContent = Number.isNaN(date.getTime()) ? "" :
      date.toLocaleString("zh-CN", {
        dateStyle: "short",
        timeStyle: "short"
      });

    button.append(title, time);
    button.addEventListener("click", () => void openConversation(item.id));

    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.className = "conversation-delete";
    deleteButton.textContent = "删除";
    deleteButton.setAttribute("aria-label", `删除对话：${title.textContent}`);
    deleteButton.disabled = busy;
    deleteButton.addEventListener("click", (event) => {
      event.stopPropagation();
      void deleteConversationFromHistory(item.id, title.textContent);
    });

    row.append(button, deleteButton);
    conversationList.appendChild(row);
  }

  highlightConversation();
}

async function deleteConversationFromHistory(id, title) {
  if (busy || !currentUserId) return;
  if (!window.confirm(`确定删除这条历史对话吗？\n\n${title}\n\n删除后无法恢复。`)) return;

  const userId = currentUserId;
  const loginVersion = authVersion;
  const current = () => userId === currentUserId && loginVersion === authVersion;

  // 使已有的列表响应失效，防止删除完成后旧列表重新覆盖页面。
  historyVersion += 1;
  historyBusy = false;
  setBusy(true);
  conversationStatus.textContent = "正在删除历史对话……";

  try {
    const session = await getSession(userId);
    if (!current()) return;

    await readJson(await fetch(`/conversations/${encodeURIComponent(id)}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${session.access_token}` }
    }));

    if (!current()) return;

    if (activeConversationId === id) {
      resetConversation();
      setBusy(true);
    }
    await loadHistory(true);
    if (current()) chatStatus.textContent = "历史对话及续聊记录已删除。";
  } catch (error) {
    if (current()) conversationStatus.textContent = errorText(error);
  } finally {
    if (current()) {
      setBusy(false);
      refreshHistoryButton.disabled = false;
      loadMoreButton.disabled = false;
    }
  }
}

async function loadHistory(reset = false) {
  if (!currentUserId || !authClient) return;
  if (historyBusy && !reset) return;

  const userId = currentUserId;
  const loginVersion = authVersion;
  const requestVersion = ++historyVersion;
  const offset = reset ? 0 : historyOffset;

  const current = () =>
    userId === currentUserId &&
    loginVersion === authVersion &&
    requestVersion === historyVersion;

  historyBusy = true;
  refreshHistoryButton.disabled = true;
  loadMoreButton.disabled = true;
  conversationStatus.textContent = "正在读取历史对话……";

  try {
    const session = await getSession(userId);
    if (!current()) return;

    const result = await readJson(await fetch(
      `/conversations?limit=20&offset=${offset}`,
      {
        headers: {
          Authorization: `Bearer ${session.access_token}`
        }
      }
    ));

    if (!current()) return;

    if (
      !Array.isArray(result.items) ||
      result.items.some((item) =>
        !item ||
        typeof item.id !== "string" ||
        typeof item.title !== "string"
      )
    ) {
      throw new Error("历史会话列表格式异常。");
    }

    if (
      result.has_more &&
      !Number.isInteger(result.next_offset)
    ) {
      throw new Error("历史会话分页信息异常。");
    }

    displayHistory(result.items, reset);

    historyOffset = result.has_more
      ? result.next_offset
      : offset + result.items.length;

    loadMoreButton.hidden = result.has_more !== true;

    conversationStatus.textContent =
      conversationList.children.length
        ? ""
        : "还没有已保存的历史对话。";
  } catch (error) {
    if (current()) {
      conversationStatus.textContent = errorText(error);
    }
  } finally {
    if (current()) {
      historyBusy = false;
      refreshHistoryButton.disabled = false;
      loadMoreButton.disabled = false;
    }
  }
}

async function openConversation(id) {
  if (busy || !currentUserId) return;

  const userId = currentUserId;
  const loginVersion = authVersion;
  const pageVersion = ++viewVersion;

  const current = () =>
    userId === currentUserId &&
    loginVersion === authVersion &&
    pageVersion === viewVersion;

  setBusy(true);
  chatStatus.textContent = "正在加载历史对话……";

  try {
    const session = await getSession(userId);
    if (!current()) return;

    const result = await readJson(await fetch(
      `/conversations/${encodeURIComponent(id)}`,
      {
        headers: {
          Authorization: `Bearer ${session.access_token}`
        }
      }
    ));

    if (!current()) return;

    if (
      typeof result.thread_id !== "string" ||
      !Array.isArray(result.messages) ||
      result.messages.some((item) =>
        !item ||
        !["user", "assistant"].includes(item.role) ||
        typeof item.content !== "string"
      )
    ) {
      throw new Error("历史消息或续聊凭证格式异常。");
    }

    threadId = result.thread_id;
    activeConversationId = id;
    messagesEl.replaceChildren();
    questionInput.value = "";

    result.messages.forEach((item) => {
      createMessage(item.role, item.content);
    });

    highlightConversation();
    scrollLatest(true);
    chatStatus.textContent = "已加载历史对话，可以继续提问。";
  } catch (error) {
    if (current()) chatStatus.textContent = errorText(error);
  } finally {
    if (current()) {
      setBusy(false);
      questionInput.focus();
    }
  }
}
