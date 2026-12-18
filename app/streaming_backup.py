import os

from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)
from google import genai

from app.models import Message, UsageRecord
from app.memory import load_chat_history


# Gemini 3.5 Flash standard API pricing per million tokens.
INPUT_PRICE_PER_MILLION = 1.50
OUTPUT_PRICE_PER_MILLION = 9.00


def calculate_cost(prompt_tokens, completion_tokens):
    input_cost = (
        prompt_tokens / 1_000_000
    ) * INPUT_PRICE_PER_MILLION

    output_cost = (
        completion_tokens / 1_000_000
    ) * OUTPUT_PRICE_PER_MILLION

    return input_cost + output_cost


@retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(3),
    wait=wait_exponential(min=1, max=5),
    reraise=True,
)
def start_gemini_stream(client, model_name, contents):
    return client.models.generate_content_stream(
        model=model_name,
        contents=contents,
    )


def stream_chat_response(
    db,
    session_id,
    gemini_api_key,
    api_key_hash,
):
    model_name = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.5-flash",
    )

    client = genai.Client(api_key=gemini_api_key)

    history = load_chat_history(
        db,
        session_id,
        window_size=10,
    )

    contents = []

    for item in history:
        role = (
            "model"
            if item.role in ("assistant", "model")
            else "user"
        )

        contents.append({
            "role": role,
            "parts": [{"text": item.content}],
        })

    full_answer = ""

    prompt_tokens = 0
    completion_tokens = 0
    total_tokens = 0

    try:
        response_stream = start_gemini_stream(
            client,
            model_name,
            contents,
        )

        for chunk in response_stream:
            if chunk.text:
                full_answer += chunk.text
                yield chunk.text

            usage = getattr(
                chunk,
                "usage_metadata",
                None,
            )

            if usage:
                prompt_tokens = max(
                    prompt_tokens,
                    getattr(
                        usage,
                        "prompt_token_count",
                        0,
                    ) or 0,
                )

                completion_tokens = max(
                    completion_tokens,
                    getattr(
                        usage,
                        "candidates_token_count",
                        0,
                    ) or 0,
                )

                total_tokens = max(
                    total_tokens,
                    getattr(
                        usage,
                        "total_token_count",
                        0,
                    ) or 0,
                )

        if not full_answer:
            raise ValueError(
                "Empty response from Gemini"
            )

        estimated_cost = calculate_cost(
            prompt_tokens,
            completion_tokens,
        )

        db.add(
            Message(
                session_id=session_id,
                role="assistant",
                content=full_answer,
                tokens=completion_tokens,
            )
        )

        db.add(
            UsageRecord(
                session_id=session_id,
                api_key_hash=api_key_hash,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cost_usd=estimated_cost,
            )
        )

        db.commit()

    except Exception:
        db.rollback()

        yield (
            "\nSorry, I couldn't complete your response. "
            "Please try again later.\n"
        )