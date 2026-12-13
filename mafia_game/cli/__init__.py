"""Terminal (CLI) presentation layer. No socket or engine logic here."""

from .display import render_chat, render_state

__all__ = ["render_chat", "render_state"]
