AI Chat Application – Backend Foundation

Project Overview

This project implements an AI Chat Application backend using FastAPI, PostgreSQL, SQLAlchemy, and Google Gemini.

It supports chat session management, persistent message storage, API key authentication, conversation history retrieval, sliding-window memory, streaming responses, rate limiting, retry handling, and token usage tracking.

Technologies Used

- Python 3.12
- FastAPI
- PostgreSQL 17
- SQLAlchemy
- Pydantic
- Google Gemini API
- Google Gen AI SDK
- Tenacity
- Pytest
- pytest-cov
- Uvicorn

Project Architecture

The application follows a modular backend architecture.

1. API Layer: FastAPI routes handle incoming HTTP requests.
2. Authentication Layer: API key verification protects application endpoints.
3. Database Layer: SQLAlchemy connects the application to PostgreSQL.
4. Data Model Layer: Database models manage sessions, messages, rate-limit events, and usage records.
5. AI Integration Layer: Google Gemini generates chat responses.
6. Memory Layer: Loads the latest 10 messages for conversation context.
7. Streaming Layer: Streams AI responses and records token usage and estimated costs.
8. Testing Layer: Pytest and FastAPI TestClient verify application functionality.

Request Flow

Client → FastAPI Routes → API Key Authentication → Database / Gemini → Response

Project Structure

Task1_Backend/
│
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── auth.py
│   ├── routes.py
│   ├── memory.py
│   └── streaming.py
│
├── tests/
│   └── test_main.py
│
├── frontend/
│
├── .env
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md

Task 1 – Backend Foundation

1. Chat Session Management

- Create new chat sessions.
- Retrieve messages belonging to a session.
- Delete chat sessions.

2. PostgreSQL Persistence

The application stores data in PostgreSQL.

Sessions table

- id
- created_at

Messages table

- id
- session_id
- role
- content
- tokens
- created_at

Messages are associated with sessions using a foreign key.

3. API Key Authentication

- Application routes are protected using an API key dependency.
- The API key is passed through the "X-API-Key" request header.
- Unauthorized requests return HTTP 401.

4. Gemini Integration

The "/chat" endpoint sends user messages to Google Gemini.

- Uses the Google Gen AI SDK.
- Loads conversation history from PostgreSQL.
- Sends conversation context to Gemini.
- Saves Gemini responses back into PostgreSQL.

5. Sliding-Window Memory

The application loads conversation history from the database and retains the latest 10 messages for the LLM request.

This manages conversation context while preserving the complete message history in PostgreSQL.

Task 2 – Streaming and Rate Limiting

1. Streaming Chat Responses

Implemented endpoint:

"POST /sessions/{session_id}/chat"

Features:

- Accepts user messages.
- Stores user messages in PostgreSQL.
- Streams Gemini responses using FastAPI "StreamingResponse".
- Saves the completed assistant response.
- Records token usage and estimated cost.

2. API Key Rate Limiting

Implemented database-backed rate limiting.

- Maximum 20 chat requests per API key per hour.
- Uses SHA-256 hashing to identify API keys without storing their original values in rate-limit records.
- Tracks requests using the "rate_limit_events" table.
- The 21st request within the one-hour window returns HTTP 429.
- Includes a "Retry-After" response header.

Example error:

{
  "detail": "Rate limit exceeded"
}

3. Tenacity Retry Mechanism

Integrated Tenacity for retry handling.

Configuration:

- Maximum attempts: 3
- Exponential backoff enabled.
- Minimum wait: 1 second.
- Maximum wait: 5 seconds.
- Friendly error message when the AI response cannot be completed.

The retry wrapper handles Gemini stream initialization failures.

4. Token and Cost Tracking

Implemented usage tracking using the "usage_records" table.

Tracks:

- Prompt tokens
- Completion tokens
- Total tokens reported by Gemini
- Estimated API cost in USD
- Session ID
- Hashed API key

Cost is calculated using the configured input and output token pricing estimates in "app/streaming.py".

5. Usage Tracking Endpoint

Implemented:

"GET /usage"

Returns usage information for the authenticated API key, including:

- Total requests
- Total prompt tokens
- Total completion tokens
- Total tokens
- Estimated total cost in USD
- Gemini model name

6. Session Isolation

Tested streaming conversations using separate sessions.

- Session 6 maintains its own conversation history.
- Session 7 maintains its own conversation history.
- Messages are stored and retrieved separately for each session.

API Endpoints

Method| Endpoint| Description
GET| "/"| Backend status
GET| "/health"| Health check
POST| "/sessions"| Create a session
POST| "/sessions/{session_id}/messages"| Save a message
GET| "/sessions/{session_id}/messages"| Retrieve message history
POST| "/chat"| Chat with Gemini
DELETE| "/sessions/{session_id}"| Delete a session
POST| "/sessions/{session_id}/chat"| Streaming chat with rate limiting
GET| "/usage"| Retrieve token and cost usage

All endpoints require API key authentication.

Installation and Setup

1. Install Python Dependencies

pip install -r requirements.txt

2. Configure Environment Variables

The project includes an ".env.example" template.

Copy it to create your local ".env" file:

Copy-Item .env.example .env

Configure the following variables in ".env":

DB_PASSWORD=your-postgres-password
API_KEY=your-secret-api-key
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-3.5-flash

Use your own private credentials.

Security: Never commit ".env" or expose API keys in GitHub. The ".gitignore" file excludes sensitive environment files.

3. Database Configuration

- Install and start PostgreSQL.
- Create the "chat_app_db" database.
- Configure the database password in ".env".
- Ensure the application database connection settings match your PostgreSQL configuration.

Run the Application

Start the FastAPI server:

python -m uvicorn app.main:app --reload

Application URL:

"http://127.0.0.1:8000"

Swagger API documentation:

"http://127.0.0.1:8000/docs"

Testing and Verification

Automated Tests

Run the test suite:

python -m pytest tests/test_main.py -v

Run the coverage report:

python -m pytest tests/test_main.py --cov=app --cov-report=term-missing

Latest verified test results:

- Total tests: 10
- Passed: 10
- Failed: 0
- Code coverage: 84%
- Required coverage: 80%

Automated Test Scenarios

- Valid API key authentication.
- Invalid API key rejection.
- Missing API key rejection.
- Session creation.
- Session isolation.
- Session not found handling.
- Session deletion.
- Rate limiting and HTTP 429 response.
- Mocked Gemini streaming and usage persistence.
- Usage endpoint verification.

Manual Verification

Task 1

- PostgreSQL database connectivity.
- Session creation.
- Message creation and retrieval.
- Session deletion.
- API key authentication.
- Unauthorized request handling.
- Sliding-window memory with 10 retained messages.
- Successful Gemini API response.
- Persistent chat history in PostgreSQL.

Task 2

- Streaming responses using "curl -N".
- Successful chat requests.
- Separate conversation histories for different sessions.
- Rate limiting after 20 requests per hour.
- HTTP 429 response for the 21st request.
- "Retry-After" response header.
- Tenacity retry configuration.
- Token usage recording.
- Estimated cost calculation.
- Successful "/usage" endpoint response.

Screenshots

Task 1

- "session_created.png"
- "get_session_messages.png"
- "delete_session.png"
- "message_created.png"
- "message_history.png"
- "sessions_table.png"
- "messages_table.png"
- "api_key_protection.png"
- "memory_sliding_window.png"
- "gemini_chat_history.png"

Task 2

- "streaming_chat_history.png"
- "session6_history.png"
- "session7_history.png"
- "rate_limit_429.png"
- "usage_tracking.png"
- "test_coverage_84_percent.png"

Learning Outcomes

- Understanding FastAPI dependency injection.
- Working with PostgreSQL and SQLAlchemy.
- Implementing API key authentication.
- Managing chat sessions and persistent messages.
- Integrating Google Gemini with a backend application.
- Implementing sliding-window conversation memory.
- Building streaming APIs with FastAPI.
- Implementing database-backed rate limiting.
- Configuring retries using Tenacity.
- Tracking token usage and estimated API costs.
- Writing automated tests with Pytest.
- Measuring code coverage.
- Managing independent conversation sessions.

Conclusion

The AI Chat Application backend successfully integrates FastAPI, PostgreSQL, SQLAlchemy, and Google Gemini.

The implementation provides persistent chat sessions, authenticated API access, context-aware AI conversations, streaming responses, rate limiting, retry handling, and token and cost tracking.

The automated test suite currently passes all 10 tests with 84% code coverage, exceeding the required 80% target.