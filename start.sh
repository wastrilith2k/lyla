#!/bin/bash
# Start Lyla - Backend and Frontend

echo "🤖 Starting Lyla..."
echo ""

# Check if .env exists
if [ ! -f .env ]; then
    echo "⚠️  No .env file found!"
    echo "Please copy .env.example to .env and add your OpenWeatherMap API key"
    echo ""
    echo "Get a free API key at: https://openweathermap.org/api"
    exit 1
fi

# Check if API key is set
if grep -q "your_api_key_here" .env; then
    echo "⚠️  OpenWeatherMap API key not configured!"
    echo "Please edit .env and add your API key"
    echo ""
    echo "Get a free API key at: https://openweathermap.org/api"
    exit 1
fi

# Start backend
echo "Starting backend server..."
cd backend
./venv/bin/python main.py &
BACKEND_PID=$!
cd ..

# Wait for backend to start
sleep 2

# Start frontend
echo "Starting frontend..."
cd frontend
npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo "✅ Lyla is running!"
echo ""
echo "📍 Frontend: http://localhost:5173"
echo "📍 Backend:  http://localhost:8000"
echo ""
echo "Press Ctrl+C to stop all servers"
echo ""

# Wait for Ctrl+C
trap "kill $BACKEND_PID $FRONTEND_PID; exit" INT
wait
