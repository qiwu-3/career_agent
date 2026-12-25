"use strict";

// 模型来源选择、用户密钥校验与清理、额度提示。
function updateModelSettings() {
  const ownKey = modelSourceInput.value === "byok";
  byokFields.hidden = !ownKey;

  modelSummary.textContent = ownKey
    ? "模型设置：自己的 Moonshot API Key"
    : "模型设置：平台模型";

  modelStatus.textContent = ownKey
    ? "使用你自己的 Moonshot 额度，不扣平台每日次数；论文检索本次不可用。"
    : "使用平台模型，每账号每天最多10次提问，按北京时间计算。";
}

function clearModelKey() {
  modelKeyInput.value = "";
}

function resetModelSettings() {
  clearModelKey();
  modelSourceInput.value = "platform";
  modelNameInput.value = "kimi-k3.1-pro";
  updateModelSettings();
}

function getModelOptions() {
  const source = modelSourceInput.value;

  if (source === "platform") {
    return {
      source: "platform",
      modelName: "kimi-k3.1-pro",
      apiKey: ""
    };
  }

  if (source !== "byok") {
    throw new Error("请选择有效的模型来源。");
  }

  const modelName = modelNameInput.value.trim();
  const apiKey = modelKeyInput.value.trim();

  if (!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$/.test(modelName)) {
    throw new Error("请填写有效的 Moonshot 模型名称。");
  }

  if (
    apiKey.length < 10 ||
    apiKey.length > 2048 ||
    /[^\x21-\x7e]/.test(apiKey)
  ) {
    throw new Error("请填写完整的 Moonshot API Key，不要包含空格或换行。");
  }

  return { source: "byok", modelName, apiKey };
}

function usageText(data, source, completed) {
  if (source === "byok") {
    return completed
      ? "回答完成。使用自己的 Moonshot 额度，未扣平台每日次数。"
      : "已接收请求，使用自己的 Moonshot 额度。";
  }

  if (Number.isInteger(data.remaining_count)) {
    return completed
      ? `今日平台提问剩余${data.remaining_count}次。`
      : `本次已计入平台额度，今日剩余${data.remaining_count}次。`;
  }

  return completed ? "回答完成。" : "请求已接收。";
}
