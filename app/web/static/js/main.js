"use strict";

// 加载登录服务并启动页面；应在其他脚本之后执行。
async function initialize() {
  resetModelSettings();

  try {
    const rememberedEmail = localStorage.getItem("career-agent-login-email");
    if (rememberedEmail) {
      byId("email").value = rememberedEmail;
      byId("remember-email").checked = true;
    }
  } catch {
    // 浏览器禁用本地存储时，仍可手动输入邮箱。
  }

  void loadMarkdown().catch(() => {
    // 非必要组件加载失败时仍可使用纯文本聊天。
  });

  statusEl.textContent = "正在加载登录组件……";

  await loadLibrary([
    "https://unpkg.com/@supabase/supabase-js@2.121.0/dist/umd/supabase.js",
    "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.121.0/dist/umd/supabase.js"
  ], () => typeof window.supabase?.createClient === "function", "登录组件");

  const config = await readJson(
    await fetch("/auth/config", { cache: "no-store" })
  );

  if (
    typeof config.url !== "string" ||
    !config.url ||
    typeof config.publishable_key !== "string" ||
    !config.publishable_key
  ) {
    throw new Error("登录配置不完整。");
  }

  authClient = window.supabase.createClient(
    config.url,
    config.publishable_key,
    {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true
      }
    }
  );

  authClient.auth.onAuthStateChange((_event, session) => {
    showSession(session);
  });

  const version = authVersion;
  const { data, error } = await authClient.auth.getSession();

  if (error) throw error;
  if (version === authVersion) showSession(data.session);
}

initialize().catch((error) => {
  statusEl.textContent =
    "登录服务加载失败：" + errorText(error);
  byId("reload-button").hidden = false;
});
