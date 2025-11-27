console.log("chat.js loaded");
const chatLog = document.querySelector("#chat-log");
console.log("chatLog element:", chatLog);
const chatForm = document.querySelector("#chat-form");
const input = document.querySelector("#message-input");
const sendBtn = document.querySelector("#send-btn");
const statusPill = document.querySelector("#status-pill");
const offersPanel = document.querySelector("#offers-panel");
const offersGrid = document.querySelector("#offers-grid");

let sessionId = window.localStorage.getItem("flightBookingSession");
if (!sessionId && window.crypto?.randomUUID) {
  sessionId = crypto.randomUUID();
  window.localStorage.setItem("flightBookingSession", sessionId);
}

function appendMessage(role, content) {
  console.log(`appendMessage called with role: ${role}, content: ${content}`);
  console.log("chatLog before append:", chatLog);
  console.log("chatLog.children.length before:", chatLog.children.length);
  const bubble = document.createElement("div");
  bubble.className = `chat-bubble ${role}`;
  bubble.textContent = content;
  console.log("Created bubble:", bubble);
  chatLog.appendChild(bubble);
  console.log("chatLog.children.length after:", chatLog.children.length);
  chatLog.scrollTop = chatLog.scrollHeight;
}

function setStatus(text) {
  statusPill.textContent = text;
}

function setLoading(isLoading) {
  sendBtn.disabled = isLoading;
  sendBtn.textContent = isLoading ? "Sending..." : "Send";
}

function renderOffers(offers) {
  if (!offers || offers.length === 0) {
    offersPanel.classList.add("hidden");
    offersGrid.innerHTML = "";
    return;
  }
  offersPanel.classList.remove("hidden");
  offersGrid.innerHTML = "";
  offers.forEach((offer) => {
    const card = document.createElement("article");
    card.className = "offer-card";
    const price = document.createElement("div");
    price.className = "offer-price";
    price.textContent = offer.price;
    card.appendChild(price);
    offer.slices.forEach((slice) => {
      const leg = document.createElement("div");
      leg.className = "offer-leg";
      leg.textContent = `${slice.origin} → ${slice.destination} (${slice.departure} - ${slice.arrival}) ${slice.carrier ?? ""} ${slice.stops_description ?? ""}`;
      card.appendChild(leg);
    });
    offersGrid.appendChild(card);
  });
}

async function sendMessage(event) {
  console.log("sendMessage called");
  event.preventDefault();
  const message = input.value.trim();
  console.log("Message:", message);
  if (!message) {
    return;
  }

  console.log("Appending user message");
  appendMessage("user", message);
  input.value = "";
  setLoading(true);
  setStatus("Thinking…");

  try {
    console.log("Fetching /api/chat");
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: sessionId,
        message,
      }),
    });
    if (!response.ok) {
      throw new Error("Server error");
    }

    const data = await response.json();
    console.log("Received response:", data);
    sessionId = data.session_id;
    window.localStorage.setItem("flightBookingSession", sessionId);

    console.log("About to append assistant message:", data.reply);
    appendMessage("assistant", data.reply);
    renderOffers(data.offers);
    setStatus(data.status || "idle");

    if (data.booking_reference) {
      const note = document.createElement("div");
      note.className = "chat-bubble assistant";
      note.textContent = `Booking reference: ${data.booking_reference}`;
      chatLog.appendChild(note);
    }
  } catch (error) {
    appendMessage("assistant", "Oops, something went wrong. Please try again.");
    setStatus("error");
    console.error(error);
  } finally {
    setLoading(false);
  }
}

chatForm.addEventListener("submit", sendMessage);

