"use strict";

// 发送问题并处理流式回答、超时、额度和历史保存状态。
byId("chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();

  const message = questionInput.value.trim();

  if (
    !message ||
    busy ||
    !currentUserId ||
    !authClient
  ) return;

  let options;

  try {
    options = getModelOptions();
  } catch (error) {
    modelSettings.open = true;
    modelStatus.textContent = errorText(error);

    if (!modelNameInput.value.trim()) {
      modelNameInput.focus();
    } else {
      modelKeyInput.focus();
    }

    return;
  }

  const source = options.source;
  const userId = currentUserId;
  const loginVersion = authVersion;
  const pageVersion = viewVersion;

  const current = () =>
    userId === currentUserId &&
    loginVersion === authVersion &&
    pageVersion === viewVersion;

  const controller = new AbortController();
  activeController = controller;

  let streaming = null;
  let completed = false;
  let receivedSession = false;
  let timedOut = false;
  let timer = null;
  let phaseLabel = "正在连接";
  let quotaMayBeConsumed = false;

  const started = performance.now();

  setBusy(true);
  chatStatus.textContent = "正在连接服务……";

  try {
    const session = await getSession(userId);
    if (!current()) return;

    createMessage("user", message);
    questionInput.value = "";

    streaming = createStreamingMessage(
      source,
      options.modelName
    );

    scrollLatest(true);

    timer = setInterval(() => {
      if (!current()) return;

      const seconds = Math.floor(
        (performance.now() - started) / 1000
      );

      streaming.summary.textContent =
        `${phaseLabel} · ${seconds}秒 · 点击展开或隐藏`;

      if (seconds >= 160) {
        timedOut = true;
        controller.abort();
      }
    }, 1000);

    const headers = {
      "Content-Type": "application/json",
      Authorization: `Bearer ${session.access_token}`
    };

    if (source === "byok") {
      headers["X-Model-Api-Key"] = options.apiKey;
    }

    const responsePromise = fetch("/chat/stream", {
      method: "POST",
      signal: controller.signal,
      headers,
      body: JSON.stringify({
        message,
        thread_id: threadId,
        model_source: source,
        model_name: options.modelName
      })
    });

    // 请求创建后清理这两个临时对象中的密钥副本。
    // 输入框在本次页面停留期间保留，供用户连续提问。
    options.apiKey = "";
    delete headers["X-Model-Api-Key"];

    const response = await responsePromise;

    await consumeStream(response, (data) => {
      if (!current()) return true;

      if (!data || typeof data.type !== "string") {
        throw new Error("流式事件格式异常。");
      }

      switch (data.type) {
        case "queue":
          phaseLabel = "等待处理名额";

          if (data.stage === "admitted") {
            phaseLabel = source === "platform"
              ? "正在核对次数"
              : "准备处理";

            if (source === "platform") {
              quotaMayBeConsumed = true;
            }
          }

          if (typeof data.text === "string") {
            streaming.phase.textContent = data.text;
            chatStatus.textContent = data.text;
          }

          streaming.summary.textContent =
            `${phaseLabel} · 点击展开或隐藏`;
          break;


        case "session":
          if (typeof data.thread_id !== "string") {
            throw new Error("服务未返回有效会话凭证。");
          }

          if (data.model_source !== source) {
            throw new Error("服务返回的模型来源与本次选择不一致。");
          }

          receivedSession = true;
          phaseLabel = "处理中";
          quotaMayBeConsumed = source === "platform";
          threadId = data.thread_id;
          if (typeof data.conversation_id === "string") {
            activeConversationId = data.conversation_id;
            highlightConversation();
          }
          chatStatus.textContent = usageText(data, source, false);
          break;

        case "status":
          if (typeof data.text === "string") {
            streaming.phase.textContent = data.text;
          }
          break;

        case "tool_status":
          updateTool(streaming, data);
          break;

        case "answer_reset":
          streaming.text = "";
          streaming.textNode.data = "";
          break;

        case "text_delta":
          if (typeof data.text === "string") {
            streaming.text += data.text;
            streaming.textNode.appendData(data.text);
            streaming.phase.textContent = "正在生成回答……";
            scrollLatest();
          }
          break;

        case "done":
          if (
            typeof data.answer !== "string" ||
            typeof data.thread_id !== "string" ||
            data.model_source !== source
          ) {
            throw new Error("最终回答格式或模型来源异常。");
          }

          completed = true;
          threadId = data.thread_id;

          if (timer !== null) {
            clearInterval(timer);
            timer = null;
          }

          renderText(streaming.body, data.answer);
          streaming.phase.textContent = "回答生成完成。";

          const seconds = Number.isFinite(data.duration_ms)
            ? (data.duration_ms / 1000).toFixed(1)
            : ((performance.now() - started) / 1000).toFixed(1);

          streaming.summary.textContent =
            `已完成 · ${seconds}秒 · 查看处理状态`;

          for (const row of streaming.toolRows.values()) {
            if (row.textContent.includes("执行中")) {
              row.textContent += "（未收到结束状态）";
            }
          }

          streaming.note.textContent = data.history_saved === true
            ? "本轮已保存到历史对话。"
            : "历史保存未确认成功，请复制需要保留的内容，不要为保存而重复发送。";

          chatStatus.textContent = usageText(data, source, true);

          if (data.history_saved === true) {
            void loadHistory(true);
          }

          scrollLatest();
          return true;

        case "error":
          if (typeof data.quota_may_be_consumed === "boolean") {
            quotaMayBeConsumed = data.quota_may_be_consumed;
          }

          throw new Error(
            typeof data.message === "string"
              ? data.message
              : "本轮处理失败。"
          );
      }

      return false;
    });

    if (current() && !completed) {
      throw new Error(
        "连接提前结束，回答可能不完整。请先查看历史记录，勿自动重复发送。"
      );
    }
  } catch (error) {
    if (current()) {
      const description = timedOut
        ? "等待时间过长，已断开接收；服务端可能仍在处理。"
        : errorText(error);

      const billing = source === "byok"
        ? "如请求已发送至 Moonshot，可能产生费用；本模式不扣平台每日次数。"
        : quotaMayBeConsumed
          ? "本次可能已占用平台次数，请勿连续重复发送。"
          : "";

      chatStatus.textContent =
        [description, billing].filter(Boolean).join(" ");

      if (streaming) {
        streaming.summary.textContent =
          "本轮未完成 · 查看处理状态";

        streaming.phase.textContent = "处理或连接中断。";
        streaming.note.classList.add("error");
        streaming.note.textContent =
          [description, billing, "已显示正文可能不完整，不保证保存成功。"]
            .filter(Boolean)
            .join(" ");

        if (!streaming.text) {
          renderText(
            streaming.body,
            "本轮没有收到完整回答。",
            false
          );
        }
      }

      if (!questionInput.value.trim()) {
        questionInput.value = message;
      }

      if (receivedSession) void loadHistory(true);
    }
  } finally {
    options.apiKey = "";

    if (timer !== null) clearInterval(timer);

    if (activeController === controller) {
      activeController = null;
    }

    if (current()) {
      setBusy(false);
      questionInput.focus();
    }
  }
});
