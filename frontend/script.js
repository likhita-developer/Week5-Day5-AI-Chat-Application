const API_BASE = "http://127.0.0.1:8000";

const messages = document.getElementById("messages");
const sessionList = document.getElementById("sessionList");
const chatForm = document.getElementById("chatForm");
const messageInput = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const statusText = document.getElementById("status");
const errorMessage = document.getElementById("errorMessage");
const apiKeyInput = document.getElementById("apiKey");

let currentSessionId = null;
let sessions = JSON.parse(localStorage.getItem("chatSessions") || "[]");
let busy = false;

apiKeyInput.value = sessionStorage.getItem("chatApiKey") || "";

function getApiKey() {
    return apiKeyInput.value.trim() ||
        sessionStorage.getItem("chatApiKey") || "";
}

function headers() {
    return {
        "Content-Type": "application/json",
        "x-api-key": getApiKey()
    };
}

function showError(message) {
    errorMessage.textContent = message;
}

function saveSessions() {
    localStorage.setItem("chatSessions", JSON.stringify(sessions));
}

function addMessage(role, text) {
    const welcome = messages.querySelector(".welcome");
    if (welcome) welcome.remove();

    const div = document.createElement("div");
    div.className = `message ${role}`;
    div.textContent = text;

    messages.appendChild(div);
    messages.scrollTop = messages.scrollHeight;

    return div;
}

function renderSessions() {
    sessionList.replaceChildren();

    sessions.forEach(sessionId => {
        const button = document.createElement("button");
        button.className = "session";
        button.textContent = `Session ${sessionId}`;

        if (Number(sessionId) === Number(currentSessionId)) {
            button.classList.add("active");
        }

        button.onclick = () => openSession(Number(sessionId));
        sessionList.appendChild(button);
    });
}
async function createSession() {
    const response = await fetch(`${API_BASE}/sessions`, {
        method: "POST",
        headers: headers()
    });

    if (!response.ok) {
        throw new Error(`Session creation failed (${response.status})`);
    }

    const data = await response.json();
    currentSessionId = Number(data.id);

    if (!currentSessionId) {
        throw new Error("Invalid session ID received.");
    }

    localStorage.setItem("currentSessionId", currentSessionId);

    sessions = [
        currentSessionId,
        ...sessions.filter(id => Number(id) !== currentSessionId)
    ];

    saveSessions();
    renderSessions();

    return currentSessionId;
}

async function openSession(sessionId) {
    if (busy) return;

    try {
        showError("");
        statusText.textContent = "Loading history...";

        const response = await fetch(
            `${API_BASE}/sessions/${sessionId}/messages`,
            { headers: headers() }
        );

        if (!response.ok) {
            throw new Error(`Could not load history (${response.status})`);
        }

        const data = await response.json();

        currentSessionId = Number(sessionId);
        localStorage.setItem("currentSessionId", currentSessionId);

        messages.replaceChildren();

        if (!data.messages || data.messages.length === 0) {
            addMessage("assistant", "This is a new conversation.");
        } else {
            data.messages.forEach(item => {
                addMessage(item.role, item.content);
            });
        }

        renderSessions();
        statusText.textContent = "Ready";

    } catch (error) {
        statusText.textContent = "Error";
        showError(error.message);
    }
}

async function streamMessage(message) {
    if (!getApiKey()) {
        showError("Please enter your API key in Settings.");
        return;
    }

    busy = true;
    sendBtn.disabled = true;
    statusText.textContent = "Loading...";
    showError("");

    try {
        if (!currentSessionId) {
            await createSession();
        }

        addMessage("user", message);
        const answer = addMessage("assistant", "");

        const response = await fetch(
            `${API_BASE}/sessions/${currentSessionId}/chat`,
            {
                method: "POST",
                headers: headers(),
                body: JSON.stringify({
                    role: "user",
                    content: message,
                    tokens: 0
                })
            }
        );

        if (response.status === 429) {
            throw new Error("Rate limit reached. Please wait and try again.");
        }

        if (response.status === 401 || response.status === 403) {
            throw new Error("Authentication failed. Check your API key.");
        }

        if (!response.ok) {
            throw new Error(`Server error: ${response.status}`);
        }

        if (!response.body) {
            throw new Error("Streaming is not supported.");
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();

        statusText.textContent = "Streaming...";

        while (true) {
            const { value, done } = await reader.read();

            if (done) break;

            answer.textContent += decoder.decode(value, {
                stream: true
            });

            messages.scrollTop = messages.scrollHeight;
        }

        answer.textContent += decoder.decode();
        statusText.textContent = "Completed";

    } catch (error) {
        statusText.textContent = "Error";
        showError(error.message);

    } finally {
        busy = false;
        sendBtn.disabled = false;
    }
}
chatForm.addEventListener("submit", async event => {
    event.preventDefault();

    const message = messageInput.value.trim();

    if (!message || busy) return;

    messageInput.value = "";
    await streamMessage(message);
});

document.getElementById("newChatBtn").addEventListener("click", () => {
    if (busy) return;

    currentSessionId = null;
    localStorage.removeItem("currentSessionId");

    messages.replaceChildren();

    const welcome = document.createElement("div");
    welcome.className = "welcome";

    const heading = document.createElement("h2");
    heading.textContent = "New Chat";

    const paragraph = document.createElement("p");
    paragraph.textContent = "Send your first message.";

    welcome.append(heading, paragraph);
    messages.appendChild(welcome);

    renderSessions();
    showError("");
    statusText.textContent = "Ready";
});

document.getElementById("saveKeyBtn").addEventListener("click", () => {
    const settingsStatus = document.getElementById("settingsStatus");
    const key = apiKeyInput.value.trim();

    if (!key) {
        settingsStatus.textContent = "Please enter an API key.";
        return;
    }

    sessionStorage.setItem("chatApiKey", key);
    settingsStatus.textContent = "API key saved for this browser tab session.";

    showError("");
});

messageInput.addEventListener("focus", () => {
    showError("");
});

async function restoreSession() {
    renderSessions();

    const savedSessionId = localStorage.getItem("currentSessionId");

    if (savedSessionId && getApiKey()) {
        await openSession(Number(savedSessionId));
    }
}

restoreSession();