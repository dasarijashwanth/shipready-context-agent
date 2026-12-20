"""ShipReady Context Agent - Fetch.ai / ASI:One agent (Merry Shipmas).

Priority submission. Uses the Agent Chat Protocol so it is usable
directly in ASI:One chat and discoverable on Agentverse.

Run locally:   pip install -r requirements.txt && python agent.py
Demo (no deps): python agent.py --demo   (or pipe context on stdin)
Deploy: register on Agentverse (mailbox agent), set AGENT_SEED env to
your own secret seed phrase, never commit it.
"""
import os
import sys
from datetime import datetime, timezone
from uuid import uuid4

from shipready_engine import analyze, format_report
from llm import enrich

SAMPLE = ("Checkout revamp. Owner: Priya. Due by Fri 2026-12-19. "
          "Acceptance criteria: Given a saved card, when user taps pay, then order confirms. "
          "Tests: QA regression pass. Rollback: feature flag off. Out of scope: refunds. "
          "Depends on payments API. Spec: https://example.com/spec. Metric: conversion +2%.")


def reply_text(user_text):
    report = format_report(analyze(user_text))
    brief = enrich(report, user_text or "")
    return report + ("\n\nExec brief (LLM enrichment):\n" + brief if brief else "")


def run_agent():
    from uagents import Agent, Context, Protocol
    from uagents_core.contrib.protocols.chat import (
        ChatAcknowledgement, ChatMessage, TextContent, chat_protocol_spec)

    agent = Agent(name="shipready-context-agent",
                  seed=os.environ.get("AGENT_SEED", "shipready-dev-seed-change-me"),
                  mailbox=True, publish_agent_details=True)
    proto = Protocol(spec=chat_protocol_spec)

    @proto.on_message(ChatMessage)
    async def handle(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
        text = "".join(item.text for item in msg.content
                       if isinstance(item, TextContent)).strip()
        ctx.logger.info(f"ShipReady request from {sender}: {len(text)} chars")
        await ctx.send(sender, ChatMessage(
            timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
            content=[TextContent(type="text", text=reply_text(
                text or "Paste your ticket or team notes and I will score ship-readiness."))]))

    @proto.on_message(ChatAcknowledgement)
    async def ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        ctx.logger.info(f"Ack from {sender}")

    agent.include(proto, publish_manifest=True)
    print(f"ShipReady agent address: {agent.address}")
    agent.run()


if __name__ == "__main__":
    if "--demo" in sys.argv:
        print(reply_text(SAMPLE))
    elif not sys.stdin.isatty():
        print(reply_text(sys.stdin.read().strip() or SAMPLE))
    else:
        try:
            run_agent()
        except ImportError:
            print("uagents not installed. Run: pip install -r requirements.txt")
            print("Demo mode instead:\n")
            print(reply_text(SAMPLE))
