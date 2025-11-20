#!/bin/bash
# Setup script for AI Feature Engineering

set -e  # Exit on error

echo "========================================="
echo "AI Feature Engineering - Setup"
echo "========================================="
echo ""

# Check Python version
PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
echo "Python version: $PYTHON_VERSION"

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo ""
    echo "Creating virtual environment..."
    python3 -m venv venv
    echo "✓ Virtual environment created"
fi

# Activate virtual environment
echo ""
echo "Activating virtual environment..."
source venv/bin/activate

# Install dependencies
echo ""
echo "Installing dependencies..."
pip install -r requirements.txt
echo "✓ Dependencies installed"

# Create .env if it doesn't exist
if [ ! -f ".env" ]; then
    echo ""
    echo "Creating .env file..."
    cp .env.example .env
    echo "✓ .env file created"
    echo ""
    echo "⚠️  IMPORTANT: Edit .env and add your API key!"
    echo "   OPENAI_API_KEY=your-key-here"
    echo ""
fi

# Start database
echo ""
echo "Starting PostgreSQL database..."
docker-compose up -d
echo "✓ Database started"

# Wait for database to be ready
echo ""
echo "Waiting for database to be ready..."
sleep 5

# Generate synthetic data
echo ""
echo "Generating synthetic data..."
python scripts/generate_data.py

echo ""
echo "========================================="
echo "Setup Complete!"
echo "========================================="
echo ""
echo "Next steps:"
echo "  1. Edit .env and add your API key"
echo "  2. Run: source venv/bin/activate"
echo "  3. Run: python run.py"
echo ""
echo "Or use: make run"
echo ""
