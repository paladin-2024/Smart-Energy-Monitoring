#!/bin/bash

# Environment Configuration Generator for Smart Energy Monitoring
# Generates .env files for development and production

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$SCRIPT_DIR/../.."

echo "=============================================="
echo "Smart Energy Monitoring - Environment Config"
echo "=============================================="
echo ""

# Development environment template
cat > "$PROJECT_ROOT/.env.development" << 'EOF'
# Smart Energy Monitoring - Development Environment
# Copy this file to .env and configure with your values

# AWS Configuration
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=your_access_key_here
AWS_SECRET_ACCESS_KEY=your_secret_key_here

# DynamoDB Configuration
DYNAMODB_TABLE_NAME=energy-monitoring-data
DYNAMODB_ENDPOINT=https://dynamodb.us-east-1.amazonaws.com

# Circuit Breaker Configuration
CIRCUIT_BREAKER_FAILURE_THRESHOLD=5
CIRCUIT_BREAKER_TIMEOUT_SECONDS=30

# Development Settings
ENVIRONMENT=development
DEBUG=true
LOG_LEVEL=DEBUG

# API Configuration (for testing)
API_HOST=localhost
API_PORT=8000

# Monitoring
GRAFANA_HOST=http://localhost:3000
INFINITY_DSN=
EOF

echo "Created: .env.development"
echo ""

# Production environment template
cat > "$PROJECT_ROOT/.env.production" << 'EOF'
# Smart Energy Monitoring - Production Environment
# Copy this file to .env and configure with your values

# AWS Configuration
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=${AWS_ACCESS_KEY_ID:-}
AWS_SECRET_ACCESS_KEY=${AWS_SECRET_ACCESS_KEY:-}

# DynamoDB Configuration
DYNAMODB_TABLE_NAME=energy-monitoring-data-prod
DYNAMODB_ENDPOINT=https://dynamodb.${AWS_REGION}.amazonaws.com

# Circuit Breaker Configuration (more conservative for production)
CIRCUIT_BREAKER_FAILURE_THRESHOLD=5
CIRCUIT_BREAKER_TIMEOUT_SECONDS=60

# Production Settings
ENVIRONMENT=production
DEBUG=false
LOG_LEVEL=INFO

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000

# Monitoring (configure with your Grafana URL)
GRAFANA_HOST=${GRAFANA_URL:-https://grafana.yourcompany.com}
INFINITY_DSN=${INFINITY_DSN:-}

# Circuit Breaker Metrics (enable in production)
METRICS_ENABLED=true
METRICS_NAMESPACE=EnergyMonitoring/Lambda
EOF

echo "Created: .env.production"
echo ""

# Lambda environment template
cat > "$PROJECT_ROOT/.env.lambda" << 'EOF'
# Lambda Environment Configuration for Smart Energy Monitoring

# Runtime
LAMBDA_FUNCTION_NAME=smsl-function
LAMBDA_MEMORY_SIZE=512
LAMBDA_TIMEOUT=30

# Circuit Breaker (configured in Lambda code, but can override)
CIRCUIT_BREAKER_FAILURE_THRESHOLD=5
CIRCUIT_BREAKER_TIMEOUT_SECONDS=30

# DynamoDB
DYNAMODB_TABLE_NAME=energy-monitoring-data

# Environment-specific settings
ENVIRONMENT=${ENVIRONMENT:-production}
DEBUG=false

# Monitoring
ENABLE_CLOUDWATCH_METRICS=true
METRICS_NAMESPACE=EnergyMonitoring/Lambda
EOF

echo "Created: .env.lambda"
echo ""

# Print usage instructions
echo "=============================================="
echo "Environment Files Created!"
echo "=============================================="
echo ""
echo "To use:"
echo "  1. Copy .env.development to .env for local development"
echo "  2. Copy .env.production to .env for production (configure AWS creds)"
echo "  3. Deploy Lambda with .env.lambda configuration"
echo ""
echo "Example:"
echo "  cp .env.development .env"
echo "  # Edit .env with your values"
echo ""
echo "For production deployment, ensure you configure:"
echo "  - AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY"
echo "  - DYNAMODB_TABLE_NAME (or create new table)"
echo ""
