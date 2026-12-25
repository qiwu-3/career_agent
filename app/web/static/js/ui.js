"use strict";

// 消息渲染、工具执行状态和聊天界面操作。
function highlightConversation() {
  conversationList.querySelectorAll("button").forEach((button) => {
    const active = button.dataset.id === activeConversationId;
    button.classList.toggle("active", active);

    if (active) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  });
}

function setBusy(value) {
  busy = value;
  sendButton.disabled = value;
  newChatButton.disabled = value;
  questionInput.disabled = value;
  modelSourceInput.disabled = value;
  modelNameInput.disabled = value;
  modelKeyInput.disabled = value;
  clearKeyButton.disabled = value;

  conversationList.querySelectorAll("button").forEach((button) => {
    button.disabled = value;
  });
    messagesEl.querySelectorAll(".message-edit").forEach((button) => {
    button.disabled = value;
  });
}

function resetConversation() {
  viewVersion += 1;
  threadId = null;
  activeConversationId = null;
  messagesEl.replaceChildren();
  questionInput.value = "";
  chatStatus.textContent = "";
  setBusy(false);
  highlightConversation();
}

function scrollLatest(force = false) {
  const nearBottom =
    messagesEl.scrollHeight -
    messagesEl.scrollTop -
    messagesEl.clientHeight < 180;

  if (force || nearBottom) {
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }
}

function renderText(body, text, markdown = true) {
  body.dataset.rawText = text;
  body.classList.remove("plain-text");

  if (
    markdown &&
    typeof window.marked?.parse === "function" &&
    typeof window.DOMPurify?.sanitize === "function"
  ) {
    try {
      const html = window.marked.parse(text, {
        gfm: true,
        breaks: true,
        async: false
      });

      body.innerHTML = window.DOMPurify.sanitize(html, {
        ALLOWED_TAGS: [
          "p", "br", "strong", "em", "del",
          "h1", "h2", "h3", "h4", "h5", "h6",
          "ul", "ol", "li", "blockquote", "pre", "code", "hr",
          "table", "thead", "tbody", "tr", "th", "td", "a"
        ],
        ALLOWED_ATTR: ["href", "title", "start"]
      });

      body.querySelectorAll("a").forEach((link) => {
        if (!/^https?:\/\//i.test(link.getAttribute("href") || "")) {
          link.removeAttribute("href");
        } else {
          link.target = "_blank";
          link.rel = "noopener noreferrer";
        }
      });

      return;
    } catch {
      // 渲染失败时显示纯文本。
    }
  }

  body.classList.add("plain-text");
  body.textContent = text;
}

function createMessage(role, text = "") {
  const element = document.createElement("article");
  element.className = `message ${role}`;

  const label = document.createElement("strong");
  label.className = "message-label";
  label.textContent = role === "user" ? "你" : "助手";

  const body = document.createElement("div");
  body.className = "message-body";
  renderText(body, text, role === "assistant");

  const actions = document.createElement("div");
  actions.className = "message-actions";

  const copyButton = document.createElement("button");
  copyButton.type = "button";
  copyButton.className = "message-action";
  copyButton.textContent = "复制";
  copyButton.setAttribute(
    "aria-label",
    role === "user" ? "复制问题" : "复制回答"
  );

  copyButton.addEventListener("click", async () => {
    // 流式生成时读取当前正文；完成后读取原始 Markdown。
    const content = body.dataset.rawText || body.textContent || "";

    if (!content.trim()) {
      copyButton.textContent = "暂无内容";
      setTimeout(() => {
        copyButton.textContent = "复制";
      }, 1500);
      return;
    }

    copyButton.disabled = true;

    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error("Clipboard unavailable");
      }

      await navigator.clipboard.writeText(content);
      copyButton.textContent = "已复制";
    } catch {
      copyButton.textContent = "请手动复制";

      // 自动选中正文，方便用户按 Ctrl+C。
      const selection = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(body);

      if (selection) {
        selection.removeAllRanges();
        selection.addRange(range);
      }
    } finally {
      copyButton.disabled = false;

      setTimeout(() => {
        copyButton.textContent = "复制";
      }, 2000);
    }
  });

  actions.appendChild(copyButton);

  if (role === "user") {
    const editButton = document.createElement("button");
    editButton.type = "button";
    editButton.className = "message-action message-edit";
    editButton.textContent = "修改";
    editButton.disabled = busy;
    editButton.title = "放回输入框修改，确认后作为新问题发送";
    editButton.setAttribute("aria-label", "修改此问题后重新提问");

    editButton.addEventListener("click", () => {
      if (busy) return;

      const existingDraft = questionInput.value.trim();

      if (
        existingDraft &&
        existingDraft !== text.trim() &&
        !window.confirm("输入框已有未发送的内容，是否替换为这条问题？")
      ) {
        return;
      }

      questionInput.value = text;

      questionInput.scrollIntoView({
        behavior: "smooth",
        block: "center"
      });

      questionInput.focus();
      questionInput.setSelectionRange(text.length, text.length);

      chatStatus.textContent =
        "已放回原问题。修改后点击发送，将作为当前会话的新一轮问题；原历史保留。";
    });

    actions.appendChild(editButton);
  }

  element.append(label, body, actions);
  messagesEl.appendChild(element);

  return { element, body };
}

function createStreamingMessage(source, modelName) {
  const message = createMessage("assistant");
  const details = document.createElement("details");
  details.className = "processing";

  const summary = document.createElement("summary");
  summary.textContent = "正在处理 · 点击展开状态";

  const description = document.createElement("p");
  description.textContent =
    "显示实际执行状态和工具结果，不包含模型内部推理。";

  const model = document.createElement("p");
  model.textContent = source === "byok"
    ? `本轮使用自己的 Moonshot API Key，模型：${modelName}`
    : "本轮使用平台模型。";

  const phase = document.createElement("p");
  phase.textContent = "等待服务响应……";

  const tools = document.createElement("ul");
  const note = document.createElement("p");
  note.className = "message-note";

  details.append(summary, description, model, phase, tools);
  message.element.insertBefore(details, message.body);
  message.element.appendChild(note);

  message.body.classList.add("plain-text");
  const textNode = document.createTextNode("");
  message.body.replaceChildren(textNode);

  return {
    ...message,
    details,
    summary,
    phase,
    tools,
    note,
    textNode,
    text: "",
    toolRows: new Map()
  };
}

function updateTool(message, event) {
  if (typeof event.id !== "string") return;

  let row = message.toolRows.get(event.id);

  if (!row) {
    row = document.createElement("li");
    message.toolRows.set(event.id, row);
    message.tools.appendChild(row);
  }

  const labels = {
    success: "有结果",
    no_match: "无匹配",
    unsupported_curriculum: "未接入该培养方案",
    needs_major: "需要专业",
    needs_version: "需要入学年级",
    data_error: "数据异常",
    retrieval_error: "检索异常",
    invalid_result: "结果校验未通过"
  };

  const label = typeof event.label === "string"
    ? event.label : "业务查询";

  const state = event.state === "running"
    ? "执行中"
    : event.state === "error" ? "执行失败" : "执行结束";

  const result = typeof event.business_status === "string"
    ? labels[event.business_status] || event.business_status
    : "";

  const duration = Number.isFinite(event.duration_ms)
    ? `，${(event.duration_ms / 1000).toFixed(1)}秒`
    : "";

  row.textContent =
    `${label}：${state}${result ? "，" + result : ""}${duration}`;

  message.phase.textContent = event.state === "running"
    ? `正在${label}……`
    : "工具已返回，等待助手整理回答……";
}
