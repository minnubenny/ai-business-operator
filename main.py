from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from agent import run_operator_turn
from database import get_all_crm_data, init_db

app = FastAPI(title="Real Business AI Operator")
init_db()


class ChatRequest(BaseModel):
    phone: str = "+919876543210"
    message: str


@app.get("/webhook")
def verify_webhook(hub_challenge: str | None = None):
    return hub_challenge or "Webhook active"


@app.post("/webhook")
async def receive_webhook(request: Request):
    payload = await request.json()
    phone = payload.get("phone", "+919876543210")
    message = payload.get("message", "")
    return run_operator_turn(phone=phone, message=message)


@app.post("/api/chat")
def chat_endpoint(req: ChatRequest):
    return run_operator_turn(phone=req.phone, message=req.message)


@app.get("/api/crm")
def crm_endpoint():
    return get_all_crm_data()


@app.get("/", response_class=HTMLResponse)
def home():
    return """
<!DOCTYPE html>
<html>
<head>
  <title>Real Business AI Operator</title>
  <style>
    body { font-family: Arial, sans-serif; margin: 0; background: #f3f4f6; display: flex; height: 100vh; }
    .chat-panel { width: 45%; background: #efeae2; display: flex; flex-direction: column; border-right: 1px solid #d1d5db; }
    .header { background: #075e54; color: #fff; padding: 14px 18px; font-weight: bold; display: flex; justify-content: space-between; align-items: center; }
    .messages { flex: 1; padding: 16px; overflow-y: auto; display: flex; flex-direction: column; gap: 10px; }
    .msg { max-width: 78%; padding: 10px 14px; border-radius: 10px; line-height: 1.4; white-space: pre-line; }
    .user { background: #dcf8c6; align-self: flex-end; }
    .bot { background: #ffffff; align-self: flex-start; }
    .input-bar { display: flex; padding: 10px; background: #f0f2f5; gap: 8px; }
    input { padding: 10px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 14px; }
    button { background: #075e54; color: #fff; border: none; padding: 10px 16px; border-radius: 6px; cursor: pointer; font-weight: bold; }
    .dash-panel { width: 55%; padding: 20px; overflow-y: auto; }
    .card { background: #fff; padding: 16px; border-radius: 10px; margin-bottom: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }
    table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 14px; }
    th, td { text-align: left; padding: 8px; border-bottom: 1px solid #e5e7eb; }
    th { background: #f9fafb; }
  </style>
</head>
<body>
  <div class="chat-panel">
    <div class="header">
      <span>WhatsApp AI Operator</span>
      <input id="phone" value="+919876543210" style="width: 145px; padding: 5px 8px; font-size: 12px;" />
    </div>
    <div id="messages" class="messages">
      <div class="msg bot">Hi! I'm the AI Business Operator. Ask about our services or book a call for tomorrow.</div>
    </div>
    <div class="input-bar">
      <input id="msgInput" placeholder="Type a message..." style="flex: 1;" onkeydown="if(event.key==='Enter') sendMsg()" />
      <button onclick="sendMsg()">Send</button>
    </div>
  </div>

  <div class="dash-panel">
    <h2>Live CRM & Calendar State</h2>
    <div class="card">
      <h3>CRM Leads</h3>
      <table>
        <thead><tr><th>Phone</th><th>Name</th><th>Interest</th><th>Status</th></tr></thead>
        <tbody id="leadsBody"></tbody>
      </table>
    </div>
    <div class="card">
      <h3>Scheduled Meetings</h3>
      <table>
        <thead><tr><th>Customer</th><th>Date</th><th>Slot</th><th>Topic</th></tr></thead>
        <tbody id="meetingsBody"></tbody>
      </table>
    </div>
  </div>

  <script>
    function addBubble(text, sender) {
      const box = document.getElementById("messages");
      const div = document.createElement("div");
      div.className = "msg " + sender;
      div.textContent = text;
      box.appendChild(div);
      box.scrollTop = box.scrollHeight;
    }

    function renderCRM(data) {
      const leadsBody = document.getElementById("leadsBody");
      leadsBody.innerHTML = data.leads.map(l =>
        `<tr><td>${l.phone}</td><td>${l.name}</td><td>${l.interest}</td><td><b>${l.status}</b></td></tr>`
      ).join("") || "<tr><td colspan='4'>No leads yet</td></tr>";

      const meetingsBody = document.getElementById("meetingsBody");
      meetingsBody.innerHTML = data.meetings.map(m =>
        `<tr><td>${m.customer_name}</td><td>${m.date}</td><td><b>${m.time_slot}</b></td><td>${m.topic}</td></tr>`
      ).join("") || "<tr><td colspan='4'>No meetings booked yet</td></tr>";
    }

    async function loadCRM() {
      const res = await fetch("/api/crm");
      renderCRM(await res.json());
    }

    async function sendMsg() {
      const input = document.getElementById("msgInput");
      const phone = document.getElementById("phone").value.trim() || "+919876543210";
      const text = input.value.trim();
      if (!text) return;
      input.value = "";
      addBubble(text, "user");

      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone, message: text })
      });
      const data = await res.json();
      addBubble(data.reply, "bot");
      renderCRM(data.crm);
    }

    loadCRM();
  </script>
</body>
</html>
"""