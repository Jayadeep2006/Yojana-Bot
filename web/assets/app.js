const sessionId = `web-${crypto.randomUUID().slice(0, 8)}`;

const sessionIdNode = document.getElementById("session-id");
const profileNode = document.getElementById("profile-json");
const schemeListNode = document.getElementById("scheme-list");
const topSchemeListNode = document.getElementById("top-scheme-list");
const resultMetaNode = document.getElementById("result-meta");
const chatWindow = document.getElementById("chat-window");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const sendBtn = document.getElementById("send-btn");
const typingNode = document.getElementById("typing");
const messageTemplate = document.getElementById("message-template");
const categoryCards = document.querySelectorAll(".category-card");
let selectedType = null;

sessionIdNode.textContent = sessionId;

function addMessage(role, text) {
  const row = messageTemplate.content.firstElementChild.cloneNode(true);
  row.classList.add(role);
  row.querySelector(".bubble").textContent = text;
  chatWindow.appendChild(row);
  chatWindow.scrollTop = chatWindow.scrollHeight;
}

function renderProfile(profile) {
  profileNode.textContent = JSON.stringify(profile || {}, null, 2);
}

function buildSchemeCard(match) {
  const card = document.createElement("article");
  card.className = "scheme-card";

  const title = document.createElement("h3");
  title.textContent = match.scheme_name;

  const score = document.createElement("div");
  score.className = "score";
  score.textContent = `Score: ${match.score}`;

  const badgeRow = document.createElement("div");
  badgeRow.className = "badge-row";

  const confidence = document.createElement("span");
  confidence.className = "badge good";
  confidence.textContent = match.confidence_tier === "top_likely" ? "Top likely" : "Other possible";

  const category = document.createElement("span");
  category.className = "badge";
  category.textContent = (match.category || "general").replace(/_/g, " ");

  badgeRow.appendChild(confidence);
  badgeRow.appendChild(category);

  const summary = document.createElement("p");
  summary.textContent = match.benefit_summary;

  const list = document.createElement("ul");
  (match.checklist || []).forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item;
    list.appendChild(li);
  });

  card.appendChild(title);
  card.appendChild(score);
  card.appendChild(badgeRow);
  card.appendChild(summary);
  card.appendChild(list);

  return card;
}

function renderSchemes(matches) {
  schemeListNode.innerHTML = "";
  topSchemeListNode.innerHTML = "";
  resultMetaNode.textContent = "";

  if (!matches || matches.length === 0) {
    const empty = document.createElement("div");
    empty.className = "muted";
    empty.textContent = "No matches yet. Complete intake questions.";
    topSchemeListNode.appendChild(empty);
    return;
  }

  const topLikely = matches.filter((m) => m.confidence_tier === "top_likely");
  const otherPossible = matches.filter((m) => m.confidence_tier !== "top_likely");

  resultMetaNode.textContent = `Showing ${matches.length} scheme suggestions`;

  if (topLikely.length === 0) {
    const note = document.createElement("div");
    note.className = "muted";
    note.textContent = "No high-confidence schemes yet. Share a few more details.";
    topSchemeListNode.appendChild(note);
  } else {
    topLikely.forEach((match) => topSchemeListNode.appendChild(buildSchemeCard(match)));
  }

  if (otherPossible.length === 0) {
    const note = document.createElement("div");
    note.className = "muted";
    note.textContent = "No additional possibilities right now.";
    schemeListNode.appendChild(note);
  } else {
    otherPossible.forEach((match) => schemeListNode.appendChild(buildSchemeCard(match)));
  }
}

async function sendMessage(text) {
  typingNode.classList.remove("hidden");
  sendBtn.disabled = true;

  try {
    const response = await fetch("/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        session_id: sessionId,
        user_message: text,
        channel: "web",
        selected_type: selectedType,
      }),
    });

    if (!response.ok) {
      throw new Error("Request failed");
    }

    const data = await response.json();
    addMessage("assistant", data.bot_message);
    renderProfile(data.profile);
    renderSchemes(data.matches);
  } catch (error) {
    addMessage("assistant", "Something went wrong. Please try again.");
  } finally {
    typingNode.classList.add("hidden");
    sendBtn.disabled = false;
  }
}

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = chatInput.value.trim();
  if (!text) return;

  addMessage("user", text);
  chatInput.value = "";
  await sendMessage(text);
});

categoryCards.forEach((btn) => {
  btn.addEventListener("click", async () => {
    const prompt = btn.dataset.prompt;
    const type = btn.dataset.type;
    if (!prompt) return;

    selectedType = type || null;
    categoryCards.forEach((card) => card.classList.remove("is-selected"));
    btn.classList.add("is-selected");

    addMessage("user", prompt);
    await sendMessage(prompt);
  });
});

addMessage(
  "assistant",
  "Namaste. I am YojanaBot. Please tell me your occupation, income, and whether you have a BPL card."
);
renderProfile({});
renderSchemes([]);
