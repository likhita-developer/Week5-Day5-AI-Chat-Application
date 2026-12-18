from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Message


def load_chat_history(
    db: Session,
    session_id: int,
    window_size: int = 10
):
    statement = (
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
    )

    messages = db.scalars(statement).all()

    # Load full history, then keep the latest messages
    history = list(reversed(messages))

    # Apply sliding window
    return history[-window_size:]