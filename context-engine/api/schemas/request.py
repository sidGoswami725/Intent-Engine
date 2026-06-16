"""
api/schemas/request.py

Pydantic request models for every API endpoint.
"""

from pydantic import BaseModel, Field, HttpUrl
from typing import Optional


class BrowserContextRequest(BaseModel):
    """
    Payload sent by the browser extension.

    The extension captures the active tab's title, URL, and visible
    page text for richer intent extraction.
    """

    title: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="The <title> of the active browser tab.",
        examples=["How To Make Paneer Butter Masala - YouTube"],
    )
    url: Optional[str] = Field(
        default=None,
        description="Full URL of the active tab (used for domain-level signals).",
        examples=["https://www.youtube.com/watch?v=abc123"],
    )
    page_text: Optional[str] = Field(
        default=None,
        max_length=3000,
        description="First ~2000 chars of visible page text (scripts/styles stripped).",
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "title": "How To Make Paneer Butter Masala",
                "url": "https://www.youtube.com/watch?v=abc123",
                "page_text": "Paneer Butter Masala Recipe Ingredients: 250g paneer, 2 tbsp butter, 1 cup cream...",
            }
        }
    }


class LinkContextRequest(BaseModel):
    """
    Payload for the Magic Link Resolver.

    The frontend sends a URL; the backend scrapes the content
    (YouTube transcript or article text) and runs intent extraction.
    """

    url: str = Field(
        ...,
        min_length=5,
        max_length=2000,
        description="URL to scrape (YouTube video, blog, article, etc.).",
        examples=["https://www.youtube.com/watch?v=abc123"],
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            }
        }
    }


class CalendarContextRequest(BaseModel):
    """
    Payload sent from Google Calendar (or any calendar integration).
    
    The upstream adapter normalises calendar-specific fields into
    this unified schema before calling the API.
    """

    event_title: str = Field(
        ...,
        min_length=1,
        max_length=300,
        description="Title / summary of the calendar event.",
        examples=["Birthday Party"],
    )
    event_description: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Optional description / notes attached to the event.",
        examples=["15 guests expected. Cake from the bakery needed."],
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "event_title": "Birthday Party",
                "event_description": "15 guests expected",
            }
        }
    }