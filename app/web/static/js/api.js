"use strict";

// 外部组件加载、JSON 响应处理和登录凭证读取。
function loadScript(url) {
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    let finished = false;

    function finish(error) {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      script.onload = null;
      script.onerror = null;

      if (error) {
        script.remove();
        reject(error);
      } else {
        resolve();
      }
    }

    const timer = setTimeout(
      () => finish(new Error("组件加载超时。")),
      12000
    );

    script.src = url;
    script.async = true;
    script.onload = () => finish();
    script.onerror = () => finish(new Error("组件加载失败。"));
    document.head.appendChild(script);
  });
}

async function loadLibrary(urls, ready, name) {
  if (ready()) return;

  for (const url of urls) {
    try {
      await loadScript(url);
      if (ready()) return;
    } catch {
      // 当前 CDN 失败后尝试备用地址。
    }
  }

  throw new Error(`${name}加载失败，请检查网络后重新加载。`);
}

async function loadMarkdown() {
  await Promise.all([
    loadLibrary([
      "https://unpkg.com/marked@18.4.4/lib/marked.umd.js",
      "https://cdn.jsdelivr.net/npm/marked@18.4.4/lib/marked.umd.js"
    ], () => typeof window.marked?.parse === "function", "Markdown组件"),
    loadLibrary([
      "https://cdn.jsdelivr.net/npm/dompurify@3.5.2/dist/purify.min.js",
      "https://unpkg.com/dompurify@3.5.2/dist/purify.min.js"
    ], () => typeof window.DOMPurify?.sanitize === "function", "内容显示组件")
  ]);
}

async function readJson(response) {
  const result = await response.json().catch(() => null);

  if (!response.ok) {
    throw new Error(
      typeof result?.detail === "string"
        ? result.detail
        : response.status === 429
          ? "请求过于频繁，请稍后再试。"
          : `请求失败，状态码：${response.status}`
    );
  }

  if (result === null) throw new Error("服务返回格式异常。");
  return result;
}

async function getSession(userId) {
  const { data, error } = await authClient.auth.getSession();
  if (error) throw error;

  if (!data.session || data.session.user.id !== userId) {
    throw new Error("登录已失效，请重新登录。");
  }

  return data.session;
}
