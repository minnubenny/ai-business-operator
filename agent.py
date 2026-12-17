import json
import os
from datetime import datetime, timedelta
from typing import TypedDict

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from database import (
    book_meeting,
    get_all_crm_data,
    get_available_slots,
    get_or_create_lead,
    update_lead,
)

load_dotenv()

llm = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0.2,
    api_key=os.getenv("GROQ_API_KEY"),
)


class OperatorState(TypedDict):
    phone: str
    user_message: str
    lead: dict
    available_slots: list[str]
    target_date: str
    reply: str


def load_lead_node(state: OperatorState) -> dict:
    lead = get_or_create_lead(state["phone"])
    return {"lead": lead}


def analyze_and_act_node(state: OperatorState) -> dict:
    phone = state["phone"]
    msg = state["user_message"]
    lead = state["lead"]

    today = datetime.now().strftime("%Y-%m-%d")
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    slots_tomorrow = get_available_slots(tomorrow)

    system_prompt = f"""
You are a helpful AI Business Operator handling incoming customer messages.
Current date: {today}
Tomorrow's date: {tomorrow}
Available meeting slots for tomorrow ({tomorrow}): {slots_tomorrow}

Current CRM Lead Record:
- Phone: {lead['phone']}
- Name: {lead['name']}
- Interest: {lead['interest']}
- Status: {lead['status']}

Your job:
1. Extract any new `name` or `interest` mentioned by the user (if not already clear, keep null).
2. Decide if the user is:
   - asking_slots: asking for availability or wanting to schedule/book a meeting
   - confirming_slot: choosing one of the available slots (e.g. "10:00 AM", "11:30 AM", "02:00 PM", "04:00 PM") to book a meeting
   - general_chat: asking questions, greeting, or sharing info

Return ONLY valid JSON with these exact keys:
{{
  "name": string or null,
  "interest": string or null,
  "action": "asking_slots" | "confirming_slot" | "general_chat",
  "chosen_slot": string or null,
  "date": string,
  "reply": string
}}

Rules for `reply`:
- Keep it friendly, clear, and concise (like a real business operator).
- If `action` is "asking_slots", mention the available slots for `date` ({tomorrow}) and ask which time works best.
- If `action` is "confirming_slot" and `chosen_slot` is provided, confirm the booking clearly.
"""

    response = llm.invoke(
        [
            SystemMessage(content=system_prompt),
            HumanMessage(content=msg),
        ]
    )

    raw = response.content.strip()
    # Strip markdown code fences if the model includes them
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = {
            "name": None,
            "interest": None,
            "action": "general_chat",
            "chosen_slot": None,
            "date": tomorrow,
            "reply": response.content.strip(),
        }

    extracted_name = data.get("name")
    extracted_interest = data.get("interest")
    action = data.get("action", "general_chat")
    chosen_slot = data.get("chosen_slot")
    target_date = data.get("date") or tomorrow
    reply = data.get("reply") or "How can I help you today?"

    # Update CRM if new details were shared
    if extracted_name or extracted_interest:
        lead = update_lead(
            phone=phone,
            name=extracted_name,
            interest=extracted_interest,
        )

    # Execute booking if user confirmed a slot
    if action == "confirming_slot" and chosen_slot:
        customer_name = lead["name"] if lead["name"] != "Unknown Prospect" else "Valued Lead"
        topic = lead["interest"] if lead["interest"] != "General Inquiry" else "Discovery Call"
        booking = book_meeting(
            phone=phone,
            customer_name=customer_name,
            date=target_date,
            time_slot=chosen_slot,
            topic=topic,
        )
        if booking["success"]:
            reply = (
                f"Done! I've booked your *{topic}* on *{booking['date']}* at *{booking['time_slot']}* "
                f"and updated your CRM profile to *Meeting Scheduled*."
            )
        else:
            remaining = get_available_slots(target_date)
            reply = (
                f"That slot isn't available anymore. Here are the open slots on {target_date}: "
                f"{', '.join(remaining)}. Which one would you like?"
            )

    updated_lead = get_or_create_lead(phone)
    return {
        "lead": updated_lead,
        "available_slots": get_available_slots(target_date),
        "target_date": target_date,
        "reply": reply,
    }


def build_agent():
    builder = StateGraph(OperatorState)
    builder.add_node("load_lead", load_lead_node)
    builder.add_node("analyze_and_act", analyze_and_act_node)

    builder.add_edge(START, "load_lead")
    builder.add_edge("load_lead", "analyze_and_act")
    builder.add_edge("analyze_and_act", END)

    conn = sqlite3.connect("checkpoints.sqlite", check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    return builder.compile(checkpointer=checkpointer)


# Note: sqlite3 import is needed for checkpointer connection
import sqlite3

operator_graph = build_agent()


def run_operator_turn(phone: str, message: str) -> dict:
    config = {"configurable": {"thread_id": phone}}
    result = operator_graph.invoke(
        {
            "phone": phone,
            "user_message": message,
        },
        config=config,
    )
    crm_snapshot = get_all_crm_data()
    return {
        "reply": result["reply"],
        "lead": result["lead"],
        "crm": crm_snapshot,
    }