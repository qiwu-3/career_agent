"use strict";

// 账号状态变化及登录、退出、模型设置和会话按钮事件。
function showSession(session) {
  const nextUserId = session?.user?.id || null;
  const changed = nextUserId !== currentUserId;

  if (changed) {
    activeController?.abort();
    authVersion += 1;
    historyVersion += 1;
    currentUserId = nextUserId;
    historyBusy = false;
    historyOffset = 0;

    resetConversation();
    resetModelSettings();

    conversationList.replaceChildren();
    conversationStatus.textContent = "";
    loadMoreButton.hidden = true;
    loadMoreButton.disabled = false;
    refreshHistoryButton.disabled = false;
  }

  const loggedIn = Boolean(nextUserId);

  loginForm.hidden = loggedIn;
  logoutButton.hidden = !loggedIn;
  chatSection.hidden = !loggedIn;

  statusEl.textContent = loggedIn
    ? `已登录：${session.user.email || "当前用户"}`
    : "登录后即可使用助手，首次使用可直接输入邮箱。";

  if (changed && loggedIn) {
    const version = authVersion;

    setTimeout(() => {
      if (version === authVersion) void loadHistory(true);
    }, 0);
  }
}

byId("reload-button").addEventListener("click", () => {
  location.reload();
});

modelSourceInput.addEventListener("change", () => {
  if (modelSourceInput.value === "platform") {
    clearModelKey();
  }

  updateModelSettings();
});

clearKeyButton.addEventListener("click", () => {
  clearModelKey();
  modelStatus.textContent =
    "API Key 已清空。再次使用自己的模型前，请重新填写。";
  modelKeyInput.focus();
});

window.addEventListener("pagehide", () => {
  clearModelKey();
  activeController?.abort();
});

window.addEventListener("pageshow", (event) => {
  if (event.persisted) clearModelKey();
});

newChatButton.addEventListener("click", () => {
  if (busy) return;
  resetConversation();
  questionInput.focus();
});

refreshHistoryButton.addEventListener("click", () => {
  void loadHistory(true);
});

loadMoreButton.addEventListener("click", () => {
  void loadHistory(false);
});

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!authClient) return;

  const email = byId("email").value.trim();
  try {
    if (byId("remember-email").checked) {
      localStorage.setItem("career-agent-login-email", email);
    } else {
      localStorage.removeItem("career-agent-login-email");
    }
  } catch {
    // 浏览器禁用本地存储时，登录仍可继续。
  }

  loginButton.disabled = true;
  statusEl.textContent = "正在发送登录邮件……";

  try {
    const { error } = await authClient.auth.signInWithOtp({
      email,
      options: {
        emailRedirectTo: location.origin + "/"
      }
    });

    if (error) throw error;
    statusEl.textContent = "邮件已发送，请打开邮箱并点击登录链接。";
  } catch (error) {
    statusEl.textContent = "发送失败：" + errorText(error);
  } finally {
    loginButton.disabled = false;
  }
});

logoutButton.addEventListener("click", async () => {
  if (!authClient) return;

  clearModelKey();
  activeController?.abort();
  logoutButton.disabled = true;

  try {
    const { error } = await authClient.auth.signOut();
    if (error) throw error;
    showSession(null);
  } catch (error) {
    statusEl.textContent = "退出失败：" + errorText(error);
  } finally {
    logoutButton.disabled = false;
  }
});
