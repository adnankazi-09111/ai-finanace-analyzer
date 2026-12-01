import { api } from './api.js?v=20261129d';
import { mountPlasmaSphere } from './sphere_3d.js?v=20261129d';

let voiceOutputEnabled = false;
let fabOrb3D = null;
let headerOrb3D = null;

export function initChatAssistant() {
  const fab = document.getElementById('chat-fab-btn');
  const fabCanvas = document.getElementById('chat-fab-canvas');
  const headerOrbCanvas = document.getElementById('chat-header-orb');
  const drawer = document.getElementById('chat-drawer');
  const closeBtn = document.getElementById('btn-close-chat');
  const form = document.getElementById('chat-form');
  const input = document.getElementById('chat-input');
  const body = document.getElementById('chat-body');
  const chipsContainer = document.getElementById('chat-chips');
  const micBtn = document.getElementById('btn-voice-input');
  const speakerBtn = document.getElementById('btn-voice-toggle');

  if (fabCanvas) {
    fabOrb3D = mountPlasmaSphere(fabCanvas, {
      radius: 1.75,
      cameraZ: 4.3,
      latCount: 44,
      lonCount: 20,
      segments: 60,
      particleCount: 700,
      opacity: 0.96,
      ambient: true,
    });
  }

  if (headerOrbCanvas) {
    headerOrb3D = mountPlasmaSphere(headerOrbCanvas, {
      radius: 1.75,
      cameraZ: 4.2,
      latCount: 42,
      lonCount: 18,
      segments: 56,
      particleCount: 650,
      opacity: 0.95,
      ambient: true,
    });
  }

  window.addEventListener('finance:toggle3d', (e) => {
    const paused = Boolean(e.detail?.paused);
    if (fabOrb3D) fabOrb3D.setPaused(paused);
    if (headerOrb3D) headerOrb3D.setPaused(paused);
  });

  if (fab && drawer) {
    fab.addEventListener('click', () => {
      drawer.classList.toggle('open');
      if (fabOrb3D) fabOrb3D.pulse();
      if (headerOrb3D) headerOrb3D.pulse();
      if (drawer.classList.contains('open')) {
        input.focus();
      }
    });
  }

  if (closeBtn && drawer) {
    closeBtn.addEventListener('click', () => drawer.classList.remove('open'));
  }

  // Voice Speech-to-Text (Microphone)
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (SpeechRecognition && micBtn) {
    const recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.lang = 'en-US';

    let isRecording = false;

    micBtn.addEventListener('click', () => {
      if (!isRecording) {
        recognition.start();
        micBtn.style.color = '#EF4444';
        micBtn.style.animation = 'pulse 1s infinite';
        isRecording = true;
      } else {
        recognition.stop();
        micBtn.style.color = 'inherit';
        micBtn.style.animation = 'none';
        isRecording = false;
      }
    });

    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      if (input) {
        input.value = transcript;
        form.dispatchEvent(new Event('submit'));
      }
    };

    recognition.onerror = () => {
      micBtn.style.color = 'inherit';
      micBtn.style.animation = 'none';
      isRecording = false;
    };

    recognition.onend = () => {
      micBtn.style.color = 'inherit';
      micBtn.style.animation = 'none';
      isRecording = false;
    };
  } else if (micBtn) {
    micBtn.title = 'Speech Recognition not supported in this browser';
    micBtn.style.opacity = '0.4';
  }

  // Voice Read-Aloud Toggle (Text-to-Speech)
  if (speakerBtn) {
    speakerBtn.addEventListener('click', () => {
      voiceOutputEnabled = !voiceOutputEnabled;
      speakerBtn.innerHTML = voiceOutputEnabled ? '🔊' : '🔇';
      speakerBtn.setAttribute('title', voiceOutputEnabled ? 'Voice output: ON' : 'Voice output: OFF');
    });
  }

  if (form && input && body) {
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const message = input.value.trim();
      if (!message) return;

      appendMessage(message, 'user');
      input.value = '';
      input.disabled = true;

      const typingId = showTypingIndicator();
      if (headerOrb3D) headerOrb3D.setMode('forecast');

      try {
        const res = await api.sendChatMessage(message);
        removeTypingIndicator(typingId);
        if (headerOrb3D) headerOrb3D.setMode('equilibrium');
        appendMessage(res.reply, 'bot');
        updateChips(res.suggested_followups);

        // Read aloud if enabled
        if (voiceOutputEnabled && 'speechSynthesis' in window) {
          const cleanText = res.reply.replace(/[*_#•]/g, '');
          const utterance = new SpeechSynthesisUtterance(cleanText);
          utterance.rate = 1.05;
          window.speechSynthesis.speak(utterance);
        }
      } catch (err) {
        removeTypingIndicator(typingId);
        if (headerOrb3D) headerOrb3D.setMode('anomaly');
        appendMessage(`Sorry, I encountered an issue: ${err.message}`, 'bot');
      } finally {
        input.disabled = false;
        input.focus();
      }
    });
  }

  if (chipsContainer && input && form) {
    chipsContainer.querySelectorAll('.chip-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const query = btn.getAttribute('data-query');
        if (query) {
          input.value = query;
          form.dispatchEvent(new Event('submit'));
        }
      });
    });
  }

  function updateChips(followups) {
    if (!chipsContainer || !followups) return;
    chipsContainer.innerHTML = followups.map(text => `
      <button class="chip-btn" data-query="${text}">${text}</button>
    `).join('');

    chipsContainer.querySelectorAll('.chip-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const query = btn.getAttribute('data-query');
        if (input) {
          input.value = query;
          form.dispatchEvent(new Event('submit'));
        }
      });
    });
  }

  function appendMessage(text, sender) {
    const msgEl = document.createElement('div');
    msgEl.className = `chat-msg chat-msg-${sender}`;

    const token = localStorage.getItem('token') || '';

    let formatted = text
      .replace(/^### (.*$)/gim, '<h4 style="margin:4px 0 8px 0; font-size:14px; font-weight:700;">$1</h4>')
      .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
      .replace(/\[(.*?)\]\((.*?)\)/g, (match, label, href) => {
        const separator = href.includes('?') ? '&' : '?';
        const authenticatedHref = token ? `${href}${separator}token=${encodeURIComponent(token)}` : href;
        return `<a href="${authenticatedHref}" target="_blank" style="display:inline-block; margin:4px 0; padding:6px 12px; background:#4F46E5; color:#FFFFFF; text-decoration:none; border-radius:6px; font-weight:600; font-size:12px; box-shadow:0 1px 2px rgba(0,0,0,0.1);">${label}</a>`;
      })
      .replace(/\n\n/g, '<br><br>')
      .replace(/\n- /g, '<br>• ')
      .replace(/\n• /g, '<br>• ');

    msgEl.innerHTML = formatted;
    body.appendChild(msgEl);
    body.scrollTop = body.scrollHeight;
  }

  function showTypingIndicator() {
    const id = 'typing-' + Date.now();
    const typingEl = document.createElement('div');
    typingEl.id = id;
    typingEl.className = 'chat-msg chat-msg-bot';
    typingEl.style.opacity = '0.7';
    typingEl.textContent = 'Thinking and analyzing your financial data...';
    body.appendChild(typingEl);
    body.scrollTop = body.scrollHeight;
    return id;
  }

  function removeTypingIndicator(id) {
    const el = document.getElementById(id);
    if (el) el.remove();
  }
}
