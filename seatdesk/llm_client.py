"""LLM trip-query extraction and advisory embedding client (mock default, optional Gemini)."""
import os

from dotenv import load_dotenv

from mock_llm import mock_embed, mock_parse_trip_request
from schemas import TripQuery

load_dotenv()


def extract_trip_query(text: str) -> TripQuery:
    """Parse free-text trip search input into a validated TripQuery."""
    mode = (os.getenv("LLM_MODE") or "mock").strip().lower()
    if mode == "gemini":
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is required when LLM_MODE=gemini")
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=text,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=TripQuery,
                system_instruction=(
                    "Extract bus trip filters (origin, destination, max_fare_inr, bus_type) "
                    "for Indian intercity bus routes. Return null for absent fields."
                ),
            ),
        )
        raw = response.text or ""
    else:
        raw = mock_parse_trip_request(text)

    if not raw or not raw.strip():
        raise ValueError("Model returned an empty reply")
    return TripQuery.model_validate_json(raw)


def embed_text(text: str) -> list[float]:
    """Return an embedding vector for text using mock_embed (or Gemini if configured)."""
    mode = (os.getenv("LLM_MODE") or "mock").strip().lower()
    if mode == "gemini":
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is required when LLM_MODE=gemini")
        from google import genai

        client = genai.Client(api_key=api_key)
        response = client.models.embed_content(
            model="gemini-embedding-001",
            contents=text,
        )
        return list(response.embeddings[0].values)
    return mock_embed(text)
