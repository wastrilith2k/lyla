#!/bin/bash
# Script to run Lyla - AI Personal Assistant Dashboard

echo "============================================================"
echo "🤖 Starting Lyla - Your AI Personal Assistant"
echo "   Inspired by Spider-Man 2099's hologram companion"
echo "============================================================"
echo ""
echo "Make sure Ollama is running:"
echo "  ollama serve"
echo ""
echo "Dashboard will open at: http://localhost:8501"
echo ""
echo "Features:"
echo "  📰 Overview - Daily briefings with AI summaries"
echo "  🔍 Search - Semantic search using Lyla's memory (RAG)"
echo "  💬 Ask Lyla - Ask questions about your data"
echo "  📊 Analytics - Trends and statistics"
echo "  🔧 Orchestrator - Full AI workflow"
echo ""
echo "Press Ctrl+C to stop Lyla"
echo "============================================================"
echo ""

# Set environment variables
export PYTHONPATH=.
export VERIFY_SSL=false
export DEV_MODE=true
# Run the dashboard
./venv/bin/streamlit run src/ui/streamlit_app.py
