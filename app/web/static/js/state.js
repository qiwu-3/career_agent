"use strict";

// 共享页面元素引用、会话状态和错误信息格式化。
const byId = (id) => document.getElementById(id);
const statusEl = byId("status");
const loginForm = byId("login-form");
const loginButton = byId("login-button");
const logoutButton = byId("logout-button");
const chatSection = byId("chat-section");
const questionInput = byId("question");
const sendButton = byId("send-button");
const newChatButton = byId("new-chat-button");
const messagesEl = byId("messages");
const chatStatus = byId("chat-status");
const conversationList = byId("conversation-list");
const conversationStatus = byId("conversation-status");
const loadMoreButton = byId("load-more-button");
const refreshHistoryButton = byId("refresh-history-button");

const modelSettings = byId("model-settings");
const modelSummary = byId("model-summary");
const modelSourceInput = byId("model-source");
const modelNameInput = byId("model-name");
const modelKeyInput = byId("model-api-key");
const byokFields = byId("byok-fields");
const modelStatus = byId("model-status");
const clearKeyButton = byId("clear-key-button");

let authClient = null;
let currentUserId = null;
let threadId = null;
let activeConversationId = null;
let busy = false;
let authVersion = 0;
let viewVersion = 0;
let historyVersion = 0;
let historyOffset = 0;
let historyBusy = false;
let activeController = null;

const errorText = (error) =>
  error instanceof Error ? error.message : "发生未知错误。";
