const chatMessages = document.getElementById('chatMessages');
const chatForm = document.getElementById('chatForm');
const chatInput = document.getElementById('chatInput');
const chatSuggestions = document.getElementById('chatSuggestions');

function appendMessage(role, text) {
  const wrap = document.createElement('div');
  wrap.className = `chat-msg ${role === 'user' ? 'from-user' : ''}`;
  wrap.innerHTML = `
    <span class="who">${role === 'user' ? 'You' : 'Assistant'}</span>
    <div class="chat-bubble">${escapeHTML(text)}</div>
  `;
  chatMessages.appendChild(wrap);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  return wrap;
}

function escapeHTML(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML.replace(/\n/g, '<br/>');
}

function showTyping() {
  const wrap = document.createElement('div');
  wrap.className = 'chat-msg';
  wrap.id = 'typingIndicator';
  wrap.innerHTML = `
    <span class="who">Assistant</span>
    <div class="chat-bubble"><span class="typing-dots"><span></span><span></span><span></span></span></div>
  `;
  chatMessages.appendChild(wrap);
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

function hideTyping() {
  document.getElementById('typingIndicator')?.remove();
}

async function sendMessage(text) {
  if (!text.trim()) return;
  chatSuggestions.style.display = 'none';
  appendMessage('user', text);
  showTyping();
  try {
    const res = await DevHubAPI.sendChat(text);
    hideTyping();
    if (res) appendMessage('assistant', res.reply);
  } catch (e) {
    hideTyping();
    appendMessage('assistant', "I couldn't reach the assistant service. Check that ANTHROPIC_API_KEY is configured on the backend and try again.");
  }
}

chatForm.addEventListener('submit', (e) => {
  e.preventDefault();
  const text = chatInput.value;
  chatInput.value = '';
  chatInput.style.height = 'auto';
  sendMessage(text);
});

chatInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    chatForm.requestSubmit();
  }
});

chatInput.addEventListener('input', () => {
  chatInput.style.height = 'auto';
  chatInput.style.height = Math.min(chatInput.scrollHeight, 100) + 'px';
});

chatSuggestions.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-q]');
  if (!btn) return;
  sendMessage(btn.dataset.q);
});

// =====================================================
// LOAD PRIOR HISTORY
// =====================================================
(async function loadHistory() {
  try {
    const res = await DevHubAPI.getChatHistory();
    if (!res || !res.history || !res.history.length) return;
    chatSuggestions.style.display = 'none';
    chatMessages.innerHTML = '';
    res.history.forEach((msg) => appendMessage(msg.role === 'user' ? 'user' : 'assistant', msg.content));
  } catch (err) {
    console.error(err);
  }
})();
