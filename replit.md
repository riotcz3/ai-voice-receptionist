# AI Voice Receptionist for Restaurants

## Overview
A full-stack AI voice receptionist web application for restaurants using Python/Starlette on Replit. The app integrates Twilio Voice with OpenAI's Realtime API for natural voice conversations to handle reservations, menu inquiries, and takeout orders.

## Current State
- **Status**: Development ready, awaiting Twilio and OpenAI credentials
- **Restaurant**: Spice Garden (Mumbai, India)
- **Hours**: 11:00 AM - 11:00 PM, Monday to Sunday

## Architecture

### Backend Stack
- **Starlette**: ASGI web framework for handling HTTP and WebSocket on the same port
- **Uvicorn**: ASGI server
- **Twilio Python SDK**: For voice webhook and TwiML responses
- **OpenAI Realtime API**: For GPT-4o-realtime-preview speech-to-speech conversations
- **Websockets**: For bidirectional audio streaming

### Key Files
- `server.py` - Main ASGI application with all routes and WebSocket handler
- `data/menu.json` - Restaurant menu with prices, allergens, and vegetarian flags
- `data/reservations.json` - Stored reservations
- `data/orders.json` - Takeout orders
- `templates/` - HTML templates for web interface
- `static/` - CSS and static assets

### API Endpoints
- `GET /` - Homepage with menu and setup instructions
- `GET /health` - Health check
- `POST /voice` - Twilio Voice webhook (returns TwiML)
- `WS /media` - WebSocket for Twilio Media Streams
- `GET /api/menu` - Get restaurant menu
- `GET/POST /api/reservations` - List/create reservations
- `GET/POST /api/orders` - List/create takeout orders
- `GET /api/availability` - Check table availability
- `GET /test-call` - Test interface

## Secrets Required

The following secrets must be set in Replit Secrets:
- `OPENAI_API_KEY` - OpenAI API key for Realtime API access
- `TWILIO_ACCOUNT_SID` - Twilio Account SID (optional, for making outbound calls)
- `TWILIO_AUTH_TOKEN` - Twilio Auth Token (optional)
- `TWILIO_PHONE_NUMBER` - Your Twilio phone number (optional)

**Note**: The Twilio integration was dismissed by user, so credentials should be stored as secrets manually.

## Setup Instructions

### 1. Set OpenAI API Key
Add your OpenAI API key to Replit Secrets with key `OPENAI_API_KEY`

### 2. Configure Twilio
1. Log in to Twilio Console
2. Get a phone number with Voice capabilities
3. Set the Voice webhook URL to: `https://YOUR-REPL-URL.replit.app/voice`
4. Set HTTP method to POST
5. Optionally add Twilio credentials as secrets

### 3. Deploy
- The app runs on port 5000
- Publish/deploy the Replit for a stable public URL
- Update Twilio webhook with the published URL

## AI Capabilities
The AI receptionist can:
1. **Book Reservations**: Asks for name, party size, date/time, checks availability (max 20 tables)
2. **Answer Menu Questions**: Provides prices, allergens, vegetarian options
3. **Take Takeout Orders**: Collects items, calculates total, saves order
4. **Provide Hours/Location**: 11AM-11PM in Mumbai, India
5. **Transfer to Human**: Say "human" to end AI conversation

## User Preferences
- Indian English accent for TTS (Polly.Aditi voice)
- Prices in rupees (₹)
- Brief, conversational responses
- No emojis in code comments

## Recent Changes
- Initial project setup
- Created Starlette-based server with WebSocket support
- Implemented Twilio Voice webhook with TwiML
- OpenAI Realtime API integration for bidirectional audio
- JSON-based data storage for menu, reservations, orders
- Web interface with test console

## Development Commands
```bash
# Run the server
python server.py

# Or with uvicorn directly
uvicorn server:app --host 0.0.0.0 --port 5000
```
