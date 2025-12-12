import os
import json
import asyncio
import base64
import logging
from datetime import datetime
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates
from starlette.websockets import WebSocket
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from twilio.twiml.voice_response import VoiceResponse, Connect
import websockets

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

templates = Jinja2Templates(directory="templates")

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
OPENAI_REALTIME_URL = "wss://api.openai.com/v1/realtime?model=gpt-4o-realtime-preview-2024-10-01"

DATA_DIR = "data"
MENU_FILE = os.path.join(DATA_DIR, "menu.json")
RESERVATIONS_FILE = os.path.join(DATA_DIR, "reservations.json")
ORDERS_FILE = os.path.join(DATA_DIR, "orders.json")

os.makedirs(DATA_DIR, exist_ok=True)

def load_json(filepath):
    try:
        with open(filepath, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_json(filepath, data):
    with open(filepath, 'w') as f:
        json.dump(data, f, indent=2)

def get_menu():
    return load_json(MENU_FILE)

def get_reservations():
    data = load_json(RESERVATIONS_FILE)
    return data.get("reservations", [])

def save_reservation(reservation):
    data = load_json(RESERVATIONS_FILE)
    if "reservations" not in data:
        data["reservations"] = []
    data["reservations"].append(reservation)
    save_json(RESERVATIONS_FILE, data)
    return True

def check_availability(date, time, party_size):
    menu_data = get_menu()
    max_tables = menu_data.get("max_tables", 20)
    reservations = get_reservations()
    booked_tables = sum(1 for r in reservations if r.get("date") == date and r.get("time") == time)
    return booked_tables < max_tables

def get_orders():
    data = load_json(ORDERS_FILE)
    return data.get("orders", [])

def save_order(order):
    data = load_json(ORDERS_FILE)
    if "orders" not in data:
        data["orders"] = []
    data["orders"].append(order)
    save_json(ORDERS_FILE, data)
    return True

def create_reservation(name, party_size, date, time, phone=""):
    reservation = {
        "id": datetime.now().strftime("%Y%m%d%H%M%S"),
        "name": name,
        "party_size": party_size,
        "date": date,
        "time": time,
        "phone": phone,
        "created_at": datetime.now().isoformat()
    }
    save_reservation(reservation)
    return reservation

def create_order(customer_name, items, phone=""):
    menu_data = get_menu()
    all_items = []
    for category in menu_data.get("menu", {}).values():
        all_items.extend(category)
    
    item_prices = {item["name"].lower(): item["price"] for item in all_items}
    
    order_items = []
    total = 0
    for item in items:
        item_name = item.get("name", "").lower()
        quantity = item.get("quantity", 1)
        if item_name in item_prices:
            price = item_prices[item_name]
            order_items.append({
                "name": item["name"],
                "quantity": quantity,
                "price": price,
                "subtotal": price * quantity
            })
            total += price * quantity
    
    order = {
        "id": datetime.now().strftime("%Y%m%d%H%M%S"),
        "customer_name": customer_name,
        "phone": phone,
        "items": order_items,
        "total": total,
        "status": "pending",
        "created_at": datetime.now().isoformat()
    }
    save_order(order)
    return order

def get_system_instructions():
    menu_data = get_menu()
    restaurant_name = menu_data.get("restaurant_name", "Spice Garden")
    hours = menu_data.get("hours", {})
    
    menu_text = ""
    for category, items in menu_data.get("menu", {}).items():
        menu_text += f"\n{category.replace('_', ' ').title()}:\n"
        for item in items:
            allergens = ", ".join(item.get("allergens", [])) if item.get("allergens") else "none"
            veg = "vegetarian" if item.get("vegetarian") else "non-vegetarian"
            menu_text += f"  - {item['name']}: ₹{item['price']} ({veg}, allergens: {allergens})\n"
    
    return f"""You are a friendly and professional AI receptionist for {restaurant_name}, a popular restaurant located in Mumbai, India. 

RESTAURANT HOURS:
Open from {hours.get('open', '11:00 AM')} to {hours.get('close', '11:00 PM')}, {hours.get('days', 'Monday to Sunday')}.

MENU:
{menu_text}

YOUR CAPABILITIES:
1. RESERVATIONS: Help guests book tables. Ask for their name, party size (number of guests), preferred date, and time. We have {menu_data.get('max_tables', 20)} tables maximum. Use the check_availability tool to verify availability before confirming. Use make_reservation tool to book.

2. MENU INQUIRIES: Answer questions about menu items, prices (in rupees ₹), ingredients, and allergens. Be helpful with dietary restrictions.

3. HOURS & LOCATION: Provide restaurant hours and confirm we're in Mumbai, India.

4. TAKEOUT ORDERS: Take takeout orders. Collect the items they want, calculate the total, confirm the order, and use the create_order tool to save it.

5. TRANSFER TO HUMAN: If the caller says "human" or asks to speak to a real person, politely say you'll transfer them and end the conversation.

CONVERSATION STYLE:
- Speak naturally with an Indian English accent and style
- Keep responses brief and conversational (2-3 sentences max)
- Be warm, helpful, and professional
- Use appropriate Indian expressions like "certainly", "sure thing", "no problem at all"
- Confirm important details by repeating them back
- Always mention prices in rupees (₹)

IMPORTANT:
- Never make up information not in the menu
- Always verify availability before confirming reservations
- If unsure, offer to transfer to a human staff member
- End calls politely with "Thank you for calling {restaurant_name}. Have a wonderful day!"
"""

def get_tools():
    return [
        {
            "type": "function",
            "name": "check_availability",
            "description": "Check if tables are available for a specific date and time",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "The date for the reservation (e.g., '2024-12-25' or 'tomorrow')"},
                    "time": {"type": "string", "description": "The time for the reservation (e.g., '7:00 PM' or '19:00')"},
                    "party_size": {"type": "integer", "description": "Number of guests"}
                },
                "required": ["date", "time", "party_size"]
            }
        },
        {
            "type": "function",
            "name": "make_reservation",
            "description": "Create a new reservation after confirming availability",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Name for the reservation"},
                    "party_size": {"type": "integer", "description": "Number of guests"},
                    "date": {"type": "string", "description": "Date of the reservation"},
                    "time": {"type": "string", "description": "Time of the reservation"},
                    "phone": {"type": "string", "description": "Phone number (optional)"}
                },
                "required": ["name", "party_size", "date", "time"]
            }
        },
        {
            "type": "function",
            "name": "create_order",
            "description": "Create a new takeout order",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_name": {"type": "string", "description": "Customer's name"},
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "quantity": {"type": "integer"}
                            }
                        },
                        "description": "List of items with name and quantity"
                    },
                    "phone": {"type": "string", "description": "Phone number for pickup notification"}
                },
                "required": ["customer_name", "items"]
            }
        },
        {
            "type": "function",
            "name": "get_menu_info",
            "description": "Get information about menu items, prices, or allergens",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What the customer is asking about (e.g., 'vegetarian options', 'gluten-free', 'biryani price')"}
                },
                "required": ["query"]
            }
        }
    ]

def handle_tool_call(tool_name, arguments):
    logger.info(f"Tool call: {tool_name} with args: {arguments}")
    
    if tool_name == "check_availability":
        date = arguments.get("date", "")
        time = arguments.get("time", "")
        party_size = arguments.get("party_size", 2)
        available = check_availability(date, time, party_size)
        return {
            "available": available,
            "date": date,
            "time": time,
            "message": f"Tables are {'available' if available else 'not available'} for {party_size} guests on {date} at {time}"
        }
    
    elif tool_name == "make_reservation":
        name = arguments.get("name", "")
        party_size = arguments.get("party_size", 2)
        date = arguments.get("date", "")
        time = arguments.get("time", "")
        phone = arguments.get("phone", "")
        
        if not check_availability(date, time, party_size):
            return {"success": False, "message": "Sorry, no tables available for that time"}
        
        reservation = create_reservation(name, party_size, date, time, phone)
        return {
            "success": True,
            "reservation_id": reservation["id"],
            "message": f"Reservation confirmed for {name}, party of {party_size} on {date} at {time}"
        }
    
    elif tool_name == "create_order":
        customer_name = arguments.get("customer_name", "Guest")
        items = arguments.get("items", [])
        phone = arguments.get("phone", "")
        
        order = create_order(customer_name, items, phone)
        return {
            "success": True,
            "order_id": order["id"],
            "total": order["total"],
            "message": f"Order placed for {customer_name}. Total: ₹{order['total']}. Order ID: {order['id']}"
        }
    
    elif tool_name == "get_menu_info":
        query = arguments.get("query", "").lower()
        menu_data = get_menu()
        
        results = []
        for category, items in menu_data.get("menu", {}).items():
            for item in items:
                item_name = item["name"].lower()
                if query in item_name or any(query in str(v).lower() for v in item.values()):
                    results.append(item)
                elif query == "vegetarian" and item.get("vegetarian"):
                    results.append(item)
                elif query in [a.lower() for a in item.get("allergens", [])]:
                    results.append(item)
        
        if results:
            return {"items": results, "count": len(results)}
        return {"message": "No matching items found", "items": []}
    
    return {"error": f"Unknown tool: {tool_name}"}

async def index(request):
    menu_data = get_menu()
    return templates.TemplateResponse("index.html", {
        "request": request,
        "restaurant_name": menu_data.get("restaurant_name", "Spice Garden"),
        "menu": menu_data
    })

async def health(request):
    return JSONResponse({"status": "healthy", "timestamp": datetime.now().isoformat()})

async def voice(request):
    menu_data = get_menu()
    restaurant_name = menu_data.get("restaurant_name", "Spice Garden")
    
    response = VoiceResponse()
    response.say(
        f"Welcome to {restaurant_name}. I'm your AI assistant. How can I help you today? "
        "You can say reservation to book a table, menu to hear our dishes, "
        "hours for our timings, or order for takeout.",
        voice="Polly.Aditi",
        language="en-IN"
    )
    
    host = request.headers.get("x-forwarded-host", request.headers.get("host", "localhost"))
    protocol = "wss" if "https" in request.headers.get("x-forwarded-proto", "") else "wss"
    
    websocket_url = f"{protocol}://{host}/media"
    
    connect = Connect()
    connect.stream(url=websocket_url)
    response.append(connect)
    
    logger.info(f"Voice webhook called, streaming to: {websocket_url}")
    
    return Response(str(response), media_type="application/xml")

async def api_menu(request):
    return JSONResponse(get_menu())

async def api_reservations(request):
    return JSONResponse({"reservations": get_reservations()})

async def api_create_reservation(request):
    data = await request.json()
    
    required_fields = ["name", "party_size", "date", "time"]
    for field in required_fields:
        if field not in data:
            return JSONResponse({"error": f"Missing required field: {field}"}, status_code=400)
    
    if not check_availability(data["date"], data["time"], data["party_size"]):
        return JSONResponse({"error": "No tables available for that time"}, status_code=409)
    
    reservation = {
        "id": datetime.now().strftime("%Y%m%d%H%M%S"),
        "name": data["name"],
        "party_size": data["party_size"],
        "date": data["date"],
        "time": data["time"],
        "phone": data.get("phone", ""),
        "created_at": datetime.now().isoformat()
    }
    
    save_reservation(reservation)
    return JSONResponse({"success": True, "reservation": reservation}, status_code=201)

async def api_availability(request):
    date = request.query_params.get("date")
    time = request.query_params.get("time")
    party_size = int(request.query_params.get("party_size", 2))
    
    if not date or not time:
        return JSONResponse({"error": "Date and time are required"}, status_code=400)
    
    available = check_availability(date, time, party_size)
    return JSONResponse({"available": available, "date": date, "time": time})

async def api_orders(request):
    return JSONResponse({"orders": get_orders()})

async def api_create_order(request):
    data = await request.json()
    
    if "items" not in data or not data["items"]:
        return JSONResponse({"error": "Order must include items"}, status_code=400)
    
    menu_data = get_menu()
    all_items = []
    for category in menu_data.get("menu", {}).values():
        all_items.extend(category)
    
    item_prices = {item["name"].lower(): item["price"] for item in all_items}
    
    order_items = []
    total = 0
    for item in data["items"]:
        item_name = item.get("name", "").lower()
        quantity = item.get("quantity", 1)
        if item_name in item_prices:
            price = item_prices[item_name]
            order_items.append({
                "name": item["name"],
                "quantity": quantity,
                "price": price,
                "subtotal": price * quantity
            })
            total += price * quantity
    
    order = {
        "id": datetime.now().strftime("%Y%m%d%H%M%S"),
        "customer_name": data.get("customer_name", "Guest"),
        "phone": data.get("phone", ""),
        "items": order_items,
        "total": total,
        "status": "pending",
        "created_at": datetime.now().isoformat()
    }
    
    save_order(order)
    return JSONResponse({"success": True, "order": order}, status_code=201)

async def test_call(request):
    return templates.TemplateResponse("test_call.html", {"request": request})

async def media_websocket(websocket: WebSocket):
    await websocket.accept()
    logger.info("Twilio Media Stream WebSocket connected")
    
    openai_ws = None
    stream_sid = None
    running = True
    
    async def connect_to_openai():
        nonlocal openai_ws
        if not OPENAI_API_KEY:
            logger.error("OPENAI_API_KEY not set")
            return False
        
        headers = {
            "Authorization": f"Bearer {OPENAI_API_KEY}",
            "OpenAI-Beta": "realtime=v1"
        }
        
        try:
            openai_ws = await websockets.connect(
                OPENAI_REALTIME_URL,
                additional_headers=headers,
                ping_interval=20,
                ping_timeout=20
            )
            logger.info("Connected to OpenAI Realtime API")
            
            session_update = {
                "type": "session.update",
                "session": {
                    "turn_detection": {"type": "server_vad"},
                    "input_audio_format": "g711_ulaw",
                    "output_audio_format": "g711_ulaw",
                    "voice": "alloy",
                    "instructions": get_system_instructions(),
                    "modalities": ["text", "audio"],
                    "tools": get_tools(),
                    "tool_choice": "auto"
                }
            }
            await openai_ws.send(json.dumps(session_update))
            logger.info("Session configured with tools and instructions")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to OpenAI: {e}")
            return False
    
    async def handle_openai_messages():
        nonlocal running, stream_sid
        try:
            while running and openai_ws:
                try:
                    message = await asyncio.wait_for(openai_ws.recv(), timeout=1.0)
                    data = json.loads(message)
                    event_type = data.get("type", "")
                    
                    if event_type == "session.created":
                        logger.info("OpenAI session created")
                    
                    elif event_type == "response.audio.delta":
                        audio_delta = data.get("delta", "")
                        if audio_delta and stream_sid:
                            media_message = {
                                "event": "media",
                                "streamSid": stream_sid,
                                "media": {"payload": audio_delta}
                            }
                            await websocket.send_json(media_message)
                    
                    elif event_type == "response.audio_transcript.done":
                        transcript = data.get("transcript", "")
                        logger.info(f"AI response: {transcript}")
                    
                    elif event_type == "conversation.item.input_audio_transcription.completed":
                        transcript = data.get("transcript", "")
                        logger.info(f"User said: {transcript}")
                    
                    elif event_type == "response.function_call_arguments.done":
                        call_id = data.get("call_id", "")
                        name = data.get("name", "")
                        arguments = json.loads(data.get("arguments", "{}"))
                        
                        result = handle_tool_call(name, arguments)
                        
                        function_output = {
                            "type": "conversation.item.create",
                            "item": {
                                "type": "function_call_output",
                                "call_id": call_id,
                                "output": json.dumps(result)
                            }
                        }
                        await openai_ws.send(json.dumps(function_output))
                        await openai_ws.send(json.dumps({"type": "response.create"}))
                    
                    elif event_type == "error":
                        logger.error(f"OpenAI error: {data.get('error', {})}")
                
                except asyncio.TimeoutError:
                    continue
                except websockets.exceptions.ConnectionClosed:
                    logger.info("OpenAI connection closed")
                    break
        except Exception as e:
            logger.error(f"Error in OpenAI handler: {e}")
        finally:
            running = False
    
    try:
        openai_task = None
        
        while running:
            try:
                message = await asyncio.wait_for(websocket.receive_json(), timeout=1.0)
                event_type = message.get("event")
                
                if event_type == "connected":
                    logger.info("Twilio Media Stream connected")
                
                elif event_type == "start":
                    stream_sid = message["start"]["streamSid"]
                    logger.info(f"Stream started: {stream_sid}")
                    
                    if await connect_to_openai():
                        openai_task = asyncio.create_task(handle_openai_messages())
                    else:
                        logger.error("Failed to connect to OpenAI")
                        running = False
                
                elif event_type == "media":
                    if openai_ws:
                        audio_payload = message["media"]["payload"]
                        audio_append = {
                            "type": "input_audio_buffer.append",
                            "audio": audio_payload
                        }
                        await openai_ws.send(json.dumps(audio_append))
                
                elif event_type == "stop":
                    logger.info("Twilio stream stopped")
                    running = False
                    
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Error receiving from Twilio: {e}")
                running = False
                
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        running = False
        if openai_ws:
            await openai_ws.close()
        logger.info("Media stream handler finished")

routes = [
    Route("/", index),
    Route("/health", health),
    Route("/voice", voice, methods=["POST"]),
    Route("/api/menu", api_menu),
    Route("/api/reservations", api_reservations, methods=["GET"]),
    Route("/api/reservations", api_create_reservation, methods=["POST"]),
    Route("/api/availability", api_availability),
    Route("/api/orders", api_orders, methods=["GET"]),
    Route("/api/orders", api_create_order, methods=["POST"]),
    Route("/test-call", test_call),
    WebSocketRoute("/media", media_websocket),
]

middleware = [
    Middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
]

app = Starlette(routes=routes, middleware=middleware)
app.mount("/static", StaticFiles(directory="static"), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5000)
