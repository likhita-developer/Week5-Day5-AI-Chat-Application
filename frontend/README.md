Week 5 Day 5 – Task 1: Frontend AI Chat Application

Project Overview

This project demonstrates a simple AI Chat Application frontend using HTML, CSS, JavaScript, and FastAPI.

The application supports streaming responses, session management, API key authentication, and error handling.

Technologies Used

- Python
- FastAPI
- HTML
- CSS
- JavaScript
- Uvicorn

Project Structure

Task1_Frontend/
│
├── main.py
├── index.html
├── style.css
├── script.js
├── requirements.txt
├── .env
├── README.md
└── static/

Features

1. Simple chat interface.
2. Message input and send button.
3. Progressive streaming response display.
4. Session list and conversation history.
5. API key input through the settings field.
6. Authentication error handling.
7. Rate-limit error handling (HTTP 429).
8. CORS configuration.
9. Loading and error messages.

Installation

Install the required dependencies:

pip install -r requirements.txt

Run the Backend

uvicorn main:app --reload

Backend URL:

http://127.0.0.1:8000

API documentation:

http://127.0.0.1:8000/docs

Run the Frontend

Open another terminal in the Task1_Frontend folder:

python -m http.server 5500

Open in Chrome:

http://127.0.0.1:5500/index.html

Demo API Key

For local testing, use the demo key configured in the ".env" file.

Do not share real API keys or upload ".env" to GitHub.

Testing

- Sent messages and verified progressive response display.
- Checked session list and previous conversation history.
- Tested authentication failure using an incorrect API key.
- Tested rate-limit handling using the message "test rate limit".
- Configured CORS for the local frontend.

Important Note

The current backend uses a simulated streaming response for frontend demonstration. It does not call a live Gemini or other LLM API.

Conclusion

The frontend demonstrates streaming chat, session management, API key configuration, and clear error handling using a simple web interface.