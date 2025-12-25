"""
Lyla Backend API
Simple FastAPI server for weather, email, and calendar data
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import requests
import os
from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from datetime import datetime, timedelta
import base64
from email.mime.text import MIMEText
import json

load_dotenv()

# Gmail/Calendar OAuth scopes
GMAIL_SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
CALENDAR_SCOPES = ['https://www.googleapis.com/auth/calendar.readonly']

# Weather cache (1 hour expiry to stay within API limits)
weather_cache = {}
CACHE_EXPIRY_SECONDS = 3600  # 1 hour

app = FastAPI(title="Lyla API", version="1.0.0")

# CORS middleware for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class WeatherResponse(BaseModel):
    location: str
    temperature: float
    feels_like: float
    condition: str
    humidity: int
    wind_speed: float
    forecast: list[dict] | None = None


@app.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "ok", "message": "Lyla API is running"}


@app.get("/api/weather/{zip_code}", response_model=WeatherResponse)
async def get_weather(zip_code: str):
    """
    Get weather for a specific zip code using OpenWeatherMap API
    Cached for 1 hour to stay within free tier API limits
    """
    # Check cache first
    cache_key = f"weather_{zip_code}"
    if cache_key in weather_cache:
        cached_data, cached_time = weather_cache[cache_key]
        if (datetime.now() - cached_time).total_seconds() < CACHE_EXPIRY_SECONDS:
            return cached_data

    api_key = os.getenv("OPENWEATHER_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="OpenWeatherMap API key not configured"
        )

    try:
        # Get coordinates from zip code
        geo_url = f"http://api.openweathermap.org/geo/1.0/zip?zip={zip_code},US&appid={api_key}"
        geo_response = requests.get(geo_url, timeout=10)
        geo_response.raise_for_status()
        geo_data = geo_response.json()

        lat = geo_data["lat"]
        lon = geo_data["lon"]
        location_name = geo_data.get("name", zip_code)

        # Get current weather
        weather_url = f"http://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={api_key}&units=imperial"
        weather_response = requests.get(weather_url, timeout=10)
        weather_response.raise_for_status()
        weather_data = weather_response.json()

        # Get forecast
        forecast_url = f"http://api.openweathermap.org/data/2.5/forecast?lat={lat}&lon={lon}&appid={api_key}&units=imperial"
        forecast_response = requests.get(forecast_url, timeout=10)
        forecast_response.raise_for_status()
        forecast_data = forecast_response.json()

        # Parse forecast (next 5 entries, 3-hour intervals)
        forecast_list = []
        for item in forecast_data.get("list", [])[:5]:
            forecast_list.append({
                "time": item["dt_txt"],
                "temperature": item["main"]["temp"],
                "condition": item["weather"][0]["main"],
                "description": item["weather"][0]["description"],
            })

        response = WeatherResponse(
            location=location_name,
            temperature=weather_data["main"]["temp"],
            feels_like=weather_data["main"]["feels_like"],
            condition=weather_data["weather"][0]["main"],
            humidity=weather_data["main"]["humidity"],
            wind_speed=weather_data["wind"]["speed"],
            forecast=forecast_list
        )

        # Cache the response
        weather_cache[cache_key] = (response, datetime.now())

        return response

    except requests.RequestException as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch weather data: {str(e)}"
        )
    except KeyError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Invalid response from weather API: {str(e)}"
        )


def get_gmail_service(account_name="account1"):
    """Get authenticated Gmail API service"""
    creds = None
    token_path = f"../credentials/gmail_token_{account_name}.json"
    creds_path = "../credentials/google_oauth.json"

    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, GMAIL_SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(creds_path):
                raise HTTPException(status_code=500, detail="Google OAuth credentials not found")
            flow = InstalledAppFlow.from_client_secrets_file(creds_path, GMAIL_SCOPES)
            creds = flow.run_local_server(port=0)

        with open(token_path, 'w') as token:
            token.write(creds.to_json())

    return build('gmail', 'v1', credentials=creds)


def get_calendar_service(account_name="account1"):
    """Get authenticated Calendar API service"""
    creds = None
    token_path = f"../credentials/calendar_token_{account_name}.json"
    creds_path = "../credentials/google_oauth.json"

    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, CALENDAR_SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(creds_path):
                raise HTTPException(status_code=500, detail="Google OAuth credentials not found")
            flow = InstalledAppFlow.from_client_secrets_file(creds_path, CALENDAR_SCOPES)
            creds = flow.run_local_server(port=0)

        with open(token_path, 'w') as token:
            token.write(creds.to_json())

    return build('calendar', 'v3', credentials=creds)


@app.get("/api/emails/{account_name}")
async def get_emails(account_name: str = "account1", max_results: int = 10):
    """Fetch emails from Gmail"""
    try:
        service = get_gmail_service(account_name)

        # Fetch recent emails
        results = service.users().messages().list(
            userId='me',
            maxResults=max_results,
            q='newer_than:7d'
        ).execute()

        messages = results.get('messages', [])
        emails = []

        for msg in messages:
            message = service.users().messages().get(
                userId='me',
                id=msg['id'],
                format='full'
            ).execute()

            headers = {h['name']: h['value'] for h in message['payload']['headers']}

            # Get email body
            body = ""
            if 'parts' in message['payload']:
                for part in message['payload']['parts']:
                    if part['mimeType'] == 'text/plain':
                        body = base64.urlsafe_b64decode(part['body'].get('data', '')).decode('utf-8')
                        break
            elif 'body' in message['payload'] and 'data' in message['payload']['body']:
                body = base64.urlsafe_b64decode(message['payload']['body']['data']).decode('utf-8')

            emails.append({
                'id': message['id'],
                'subject': headers.get('Subject', 'No Subject'),
                'from': headers.get('From', 'Unknown'),
                'date': headers.get('Date', ''),
                'snippet': message.get('snippet', ''),
                'body': body[:500],  # First 500 chars
                'unread': 'UNREAD' in message.get('labelIds', [])
            })

        return {"emails": emails, "count": len(emails), "account": account_name}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/calendar/{account_name}")
async def get_calendar_events(account_name: str = "account1", days_ahead: int = 7):
    """Fetch calendar events"""
    try:
        service = get_calendar_service(account_name)

        now = datetime.utcnow()
        time_min = now.isoformat() + 'Z'
        time_max = (now + timedelta(days=days_ahead)).isoformat() + 'Z'

        events_result = service.events().list(
            calendarId='primary',
            timeMin=time_min,
            timeMax=time_max,
            maxResults=50,
            singleEvents=True,
            orderBy='startTime'
        ).execute()

        events = events_result.get('items', [])

        calendar_events = []
        for event in events:
            start = event['start'].get('dateTime', event['start'].get('date'))
            end = event['end'].get('dateTime', event['end'].get('date'))

            calendar_events.append({
                'id': event['id'],
                'summary': event.get('summary', 'No Title'),
                'description': event.get('description', ''),
                'start': start,
                'end': end,
                'location': event.get('location', ''),
                'attendees': [a.get('email') for a in event.get('attendees', [])]
            })

        return {"events": calendar_events, "count": len(calendar_events), "account": account_name}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
