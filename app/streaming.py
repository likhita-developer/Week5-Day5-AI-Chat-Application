import os
import time

from google import genai

from app.models import Message, UsageRecord
from app.memory import load_chat_history


INPUT_PRICE_PER_MILLION = 1.50
OUTPUT_PRICE_PER_MILLION = 9.00

MAX_ATTEMPTS = 3


def calculate_cost(prompt_tokens, completion_tokens):
    input_cost = (
        prompt_tokens / 1_000_000
    ) * INPUT_PRICE_PER_MILLION

    output_cost = (
        completion_tokens / 1_000_000
    ) * OUTPUT_PRICE_PER_MILLION

    return input_cost + output_cost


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

    for attempt in range(1, MAX_ATTEMPTS + 1):

        full_answer = ""

        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0

        try:
            response_stream = (
                client.models.generate_content_stream(
                    model=model_name,
                    contents=contents,
                )
            )

            for chunk in response_stream:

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

                if chunk.text:
                    full_answer += chunk.text
                    yield chunk.text

            if not full_answer:
                raise ValueError(
                    "Gemini returned an empty response"
                )

            # Save the completed assistant response.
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
                    cost_usd=calculate_cost(
                        prompt_tokens,
                        completion_tokens,
                    ),
                )
            )

            db.commit()

            return

        except Exception as error:

            db.rollback()

            # Once text has been sent, restarting could
            # duplicate part of the answer.
            if full_answer:
                print(
                    "Gemini stream failed after partial output:",
                    str(error),
                )

                yield (
                    "\n[Response interrupted. "
                    "Please send your message again.]\n"
                )
                return

            print(
                f"Gemini attempt {attempt} failed:",
                str(error),
            )

            if attempt < MAX_ATTEMPTS:
                time.sleep(min(2 ** (attempt - 1), 5))
            else:
                yield (
                    "\nSorry, Gemini is temporarily unavailable. "
                    "Please try again later.\n"
                )