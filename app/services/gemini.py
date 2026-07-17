from google import genai
from google.genai import types

from app.core.config import get_settings
from app.schemas.generation import QATestCases


def generate_qa_cases(nodes: list[dict]) -> QATestCases:
    """Generate strictly validated QA cases, retrying malformed responses twice."""
    settings = get_settings()
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")
    source = "\n\n".join(
        f"NODE {node['id']} | {node['title']}\n{node['content']}" for node in nodes
    )
    prompt = (
        "Create 3 to 5 factual QA test cases using only the supplied CT-200 manual nodes. "
        "Every case must cite one or more source_node_ids from the available NODE IDs.\n\n" + source
    )
    client = genai.Client(api_key=settings.gemini_api_key)
    last_error: Exception | None = None
    for _ in range(3):
        try:
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json", response_schema=QATestCases,
                ),
            )
            result = QATestCases.model_validate_json(response.text)
            node_ids = {node["id"] for node in nodes}
            if any(not set(case.source_node_ids).issubset(node_ids) for case in result.test_cases):
                raise ValueError("Gemini cited a node outside the selection")
            return result
        except Exception as exc:
            last_error = exc
    raise RuntimeError("Gemini returned invalid structured output after 3 attempts") from last_error
