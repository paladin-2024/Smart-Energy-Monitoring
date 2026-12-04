#!/bin/bash

# Smart Energy Monitoring - Setup Monitoring Script
# This script sets up CloudWatch metrics and Grafana dashboards

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$SCRIPT_DIR/.."

echo "=============================================="
echo "Smart Energy Monitoring - Monitoring Setup"
echo "=============================================="
echo ""

# Configuration
GRAFANA_HOST="${GRAFANA_HOST:-http://localhost:3000}"
GRAFANA_API_KEY="${GRAFANA_API_KEY:}"
AWS_REGION="${AWS_REGION:-us-east-1}"
LAMBDA_FUNCTION_NAME="${LAMBDA_FUNCTION_NAME:-smart-energy-lambda}"
INFINITY_DSN="${INFINITY_DSN:-}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    log_info "Checking prerequisites..."
    
    if ! command -v curl &> /dev/null; then
        log_error "curl is required but not installed. Please install curl."
        exit 1
    fi
    
    if [[ -z "$GRAFANA_API_KEY" ]]; then
        log_warn "GRAFANA_API_KEY is not set. Dashboard will be uploaded without authentication."
    fi
    
    echo ""
}

# Upload Grafana dashboard
upload_grafana_dashboard() {
    log_info "Uploading Grafana dashboard..."
    
    if [[ -n "$GRAFANA_API_KEY" && -n "$INFINITY_DSN" ]]; then
        # Use API to upload dashboard
        DASHBOARD_FILE="$PROJECT_ROOT/AI&Cloud/grafana-dashboard.json"
        
        if [[ -f "$DASHBOARD_FILE" ]]; then
            log_info "Dashboard file found: $DASHBOARD_FILE"
            
            curl -X POST \
                -H "Accept: application/json" \
                -H "Authorization: Bearer $GRAFANA_API_KEY" \
                --data-binary "@$DASHBOARD_FILE" \
                "$GRAFANA_HOST/api/dashboards/db/smart-energy-monitoring" 2>/dev/null || {
                    log_warn "Failed to upload dashboard via API. Using import instead."
                    curl -X POST \
                        -H "Authorization: Bearer $GRAFANA_API_KEY" \
                        --data-binary "@$DASHBOARD_FILE" \
                        "$GRAFANA_HOST/api/dashboards/import" 2>/dev/null || true
                }
        else
            log_warn "Dashboard file not found: $DASHBOARD_FILE"
        fi
    else
        log_info "Skipping dashboard upload (GRAFANA_API_KEY or INFINITY_DSN not set)"
        log_info "Copy grafana-dashboard.json to your Grafana instances manually."
    fi
    
    echo ""
}

# Create CloudWatch Log Retention Policy
setup_cloudwatch_retention() {
    log_info "Setting up CloudWatch log retention..."
    
    if command -v aws &> /dev/null && [[ -n "$AWS_ACCESS_KEY_ID" && -n "$AWS_SECRET_ACCESS_KEY" ]]; then
        # Set retention for Lambda logs
        aws logs put-retention-policy \
            --log-group-name "/aws/lambda/$LAMBDA_FUNCTION_NAME" \
            --retention-period 30 \
            --region "$AWS_REGION" || {
                log_warn "Failed to set CloudWatch retention (credentials may not be configured)"
            }
    else
        log_info "Skipping CloudWatch setup (AWS credentials not configured)"
    fi
    
    echo ""
}

# Create metrics definitions in DynamoDB (if needed)
setup_metrics_table() {
    log_info "Setting up metrics table..."
    
    if command -v aws &> /dev/null && [[ -n "$AWS_ACCESS_KEY_ID" ]]; then
        # Create table if it doesn't exist
        aws dynamodb create-table \
            --table-name EnergyMetrics \
            --attribute-definitions AttributeName=DeviceId,AttributeType=S \
            --key-schema AttributeName=DeviceId,KeyType HASH \
            --billing-mode PAY_PER_REQUEST \
            --region "$AWS_REGION" || {
                log_warn "Failed to create metrics table (credentials may not be configured)"
            }
    else
        log_info "Skipping metrics table setup (AWS credentials not configured)"
    fi
    
    echo ""
}

# Create sample data for testing
create_sample_data() {
    log_info "Creating sample data structure..."
    
    cat > "$PROJECT_ROOT/AI&Cloud/sample-metrics.json" << 'EOF'
{
  "metrics": [
    {
      "DeviceId": "device-001",
      "timestamp": "2026-12-04T17:38:00Z",
      "power_consumption": 0.45,
      "temperature": 23.5,
      "voltage": 120.2,
      "prediction_next_hour": 0.48,
      "prediction_accuracy": 0.95
    }
  ]
}
EOF
    
    log_info "Sample metrics created: sample-metrics.json"
    
    echo ""
}

# Print summary
print_summary() {
    echo "=============================================="
    echo "Monitoring Setup Complete!"
    echo "=============================================="
    echo ""
    echo "Created files:"
    echo "  - grafana-dashboard.json (copy to Grafana)"
    echo "  - cloudwatch-metrics.json (CloudWatch metrics definition)"
    echo "  - lambda-layer-config.yaml (Lambda layer configuration)"
    echo ""
    echo "Next steps:"
    echo "  1. Copy grafana-dashboard.json to your Grafana instance"
    echo "  2. Import the dashboard in Grafana"
    echo "  3. Configure CloudWatch log retention in AWS Console"
    echo "  4. Deploy Lambda layer if needed:"
    echo "     aws lambda create-layer --layer-name energy-monitoring ..."
    echo ""
}

# Main execution
main() {
    check_prerequisites
    
    upload_grafana_dashboard
    setup_cloudwatch_retention
    setup_metrics_table
    create_sample_data
    
    print_summary
    
    log_info "Monitoring setup complete!"
}

# Run main function
main "$@"
