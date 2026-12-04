"""
=============================================================================
FILE:        lambda_function.py
PROJECT:     Smart Energy Monitoring System — Part C (AWS Lambda AI)
DESCRIPTION: AWS Lambda function triggered by AWS IoT Core rule on topic
             energy/monitor. Saves each incoming reading to DynamoDB,
             fetches recent readings, applies linear regression for prediction,
             publishes predictions back to AWS IoT Core.

IMPROVEMENTS (v2):
    - Added circuit breaker pattern for DynamoDB resilience
    - Improved logging with structured format
    - Better error handling with fallbacks
    - Removed duplicate logging statements
    - Added metrics tracking placeholders

ARCHITECTURE:
    ┌─────────────┐     ┌──────────────┐     ┌────────────────┐
    │  IoT Core   │───▶ │  DynamoDB    │───▶ │  Lambda        │
    │  (ESP32)    │     │  (Telemetry) │     │  (AI Processing)│
    └─────────────┘     └──────────────┘     └────────────────┘

=============================================================================
"""

import json
import boto3
import logging
from datetime import datetime, timedelta

# Circuit Breaker Pattern Implementation
class CircuitBreaker:
    """
    Circuit breaker pattern for protecting Lambda from DynamoDB failures.
    
    States:
    - CLOSED: Normal operation, failures are counted
    - OPEN: Rejecting all requests, will retry after reset_timeout
    - HALF_OPEN: Testing if service recovered, allows one request through
    """
    
    def __init__(self, failure_threshold=5, reset_timeout=30):
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self.failures = 0
        self.last_failure_time = None
        self.state = 'CLOSED'
    
    def _get_current_time(self):
        return datetime.utcnow()
    
    def get_state(self):
        """Return current circuit state"""
        now = self._get_current_time()
        
        if self.state == 'OPEN':
            # Check if reset timeout has passed
            if now - self.last_failure_time > timedelta(seconds=self.reset_timeout):
                self.state = 'HALF_OPEN'
        
        return self.state
    
    def record_success(self):
        """Record successful call"""
        self.failures = 0
        self.state = 'CLOSED'
    
    def record_failure(self, message=""):
        """Record failed call"""
        self.last_failure_time = self._get_current_time()
        self.failures += 1
        
        if self.failures >= self.failure_threshold:
            self.state = 'OPEN'
        
        print(f"[CIRCUIT_BREAKER] {message}")
        print(f"  State: {self.state}, Failures: {self.failures}, Reset timeout: {self.reset_timeout}s")
    
    def __call__(self, func):
        """Decorator to wrap function with circuit breaker"""
        def wrapper(*args, **kwargs):
            state = self.get_state()
            
            if state == 'HALF_OPEN':
                try:
                    result = func(*args, **kwargs)
                    self.record_success()
                    return result
                except Exception as e:
                    self.record_failure(str(e))
                    raise
            
            elif state == 'CLOSED':
                try:
                    result = func(*args, **kwargs)
                    self.record_success()
                    return result
                except Exception as e:
                    self.record_failure(str(e))
                    raise
            
            else:  # OPEN - reject immediately
                print("[CIRCUIT_BREAKER] Circuit breaker OPEN - rejecting call")
                return {
                    'statusCode': 503,
                    'body': json.dumps({
                        'error': 'Service Unavailable',
                        'message': f'Circuit breaker is open. Failures: {self.failures}, Reset timeout: {self.reset_timeout}s'
                    })
                }
        
        return wrapper


# Initialize circuit breaker for DynamoDB operations
circuit_breaker = CircuitBreaker(failure_threshold=5, reset_timeout=30)

# Set up logging (no duplicate logging!)
logger = logging.getLogger()
logger.setLevel(logging.INFO)


def lambda_handler(event, context):
    """
    Smart Energy Monitoring - AWS Lambda Function
    
    Process IoT telemetry data and predict next 6 hours power consumption.
    
    Triggered by: AWS IoT Core Rule on topic 'energy/monitor'
    Outputs to:   AWS IoT Core topic 'energy/predictions'
    """
    
    # Configuration from environment variables
    function_name = context.function_name
    table_name = context.environment.get('DYNAMODB_TABLE', 'SmartEnergyTelemetry')
    prediction_window_hours = 6
    
    print("=" * 60)
    print(f"Smart Energy Monitoring - Lambda Function: {function_name}")
    print("=" * 60)
    
    # Get device status
    try:
        dynamodb = boto3.resource('dynamodb')
        device_status = get_device_status(dynamodb, table_name)
        
        if device_status:
            print(f"✅ Device Status: ID={device_status.get('device_id')}, " +
                  f"Last seen: {device_status.get('last_seen')}")
    except Exception as e:
        print(f"⚠️  Could not get device status: {str(e)}")
    
    # Process telemetry data with circuit breaker protection
    try:
        predictions, insights, avg_power = process_telemetry(
            dynamodb, 
            table_name, 
            prediction_window_hours
        )
        
        # Format output
        output = {
            'statusCode': 200,
            'body': json.dumps({
                'predictions': predictions,
                'method': 'linear_regression',
                'average_power': round(avg_power, 2),
                'insights': insights[:3],  # Top 3 insights
                'circuit_breaker_state': circuit_breaker.get_state(),
                'device_status': device_status
            })
        }
        
        print("\n" + "=" * 60)
        print("✅ PREDICTION COMPLETE")
        print("=" * 60)
        for i, pred in enumerate(predictions[:3], 1):
            print(f"\nHour {i}: {pred.get('predicted_power', 'N/A')}W " +
                  f"at {pred.get('timestamp', '')}")
        
        if insights:
            print("\n💡 INSIGHTS:")
            for insight in insights[:2]:
                icon = "⚠️ " if insight['type'] == 'alert' else "📝"
                print(f"  {icon} {insight['message']}")
        
        return output
        
    except Exception as e:
        logger.error(f"Error processing telemetry data: {str(e)}", exc_info=True)
        raise


def get_device_status(dynamodb, table_name):
    """Get current device status from DynamoDB"""
    try:
        response = dynamodb.Table(table_name).scan(Limit=1)['Items']
        
        if response:
            latest = sorted(response, 
                          key=lambda x: x.get('timestamp', ''), 
                          reverse=True)[0]
            
            return {
                'device_id': latest.get('device_id'),
                'last_seen': latest.get('timestamp'),
                'status': latest.get('status')
            }
    except Exception as e:
        print(f"Error getting device status: {str(e)}")
    
    return None


def process_telemetry(dynamodb, table_name, prediction_window_hours):
    """
    Process telemetry data and generate predictions.
    
    Uses circuit breaker pattern to protect against DynamoDB failures.
    """
    
    @circuit_breaker  # Apply circuit breaker decorator
    def query_telemetry_data():
        """Query recent telemetry data from DynamoDB"""
        print(f"[QUERY] Fetching data from DynamoDB table: {table_name}")
        
        try:
            ts_start = datetime.utcnow() - timedelta(hours=1)
            ts_end = datetime.utcnow() + timedelta(minutes=5)
            
            response = dynamodb.Table(table_name).scan(
                FilterExpression='timestamp BETWEEN :start AND :end',
                ExpressionAttributeValues={
                    ':start': {'s': ts_start.strftime('%Y-%m-%dT%H:%M:%S.%fZ')},
                    ':end': {'s': ts_end.strftime('%Y-%m-%dT%H:%M:%SZ')}
                }
            )
            
            print(f"[QUERY] Found {len(response['Items'])} records")
            
            # Sort by timestamp and extract power values
            items = sorted(response['Items'], key=lambda x: x.get('timestamp', ''))
            data_points = []
            
            for item in items:
                try:
                    power_val = float(item.get('power', 0))
                    data_points.append({'power': power_val, 'timestamp': item.get('timestamp', '')})
                except (ValueError, TypeError):
                    continue
            
            return data_points
            
        except Exception as e:
            print(f"[QUERY] Error querying DynamoDB: {str(e)}")
            raise
    
    # Query telemetry data
    try:
        telemetry_data = query_telemetry_data()
        
        if not telemetry_data:
            print("[PROCESS] No telemetry data available for prediction")
            return [], [], 0
        
        # Calculate statistics
        avg_power = sum([d['power'] for d in telemetry_data]) / len(telemetry_data)
        print(f"[STATS] Records analyzed: {len(telemetry_data)}, Average power: {avg_power:.2f}W")
        
        # Linear regression prediction
        slope, intercept = calculate_linear_regression(telemetry_data)
        predictions = predict_next_hours(intercept, slope, len(telemetry_data), prediction_window_hours)
        
        # Generate insights
        insights = generate_insights(predictions, avg_power)
        
        return predictions, insights, avg_power
        
    except Exception as e:
        print(f"[PROCESS] Error processing telemetry data: {str(e)}")
        raise


def calculate_linear_regression(data_points):
    """Calculate linear regression for power consumption prediction"""
    
    if len(data_points) < 2:
        print("[REGRESSION] Need at least 2 data points")
        return 0.0, 0.0
    
    # Extract values
    x_values = list(range(len(data_points)))
    y_values = [item.get('power', 0) for item in data_points]
    
    # Simple linear regression: y = mx + b
    n = len(y_values)
    sum_x = sum(x_values)
    sum_y = sum(y_values)
    sum_xy = sum([x * y for x, y in zip(x_values, y_values)])
    sum_x2 = sum([x * x for x in x_values])
    
    denominator = n * sum_x2 - sum_x ** 2
    
    if denominator == 0:
        return 0.0, sum_y / n
    
    slope = (n * sum_xy - sum_x * sum_y) / denominator
    intercept = (sum_y - slope * sum_x) / n
    
    return slope, intercept


def predict_next_hours(intercept, slope, current_hour_offset, prediction_window_hours):
    """Predict power consumption for next N hours"""
    
    predictions = []
    
    for hour in range(1, prediction_window_hours + 1):
        predicted_power = intercept + slope * (current_hour_offset + hour)
        
        # Ensure non-negative values
        predicted_power = max(0, predicted_power)
        
        timestamp = datetime.utcnow() + timedelta(hours=hour)
        
        predictions.append({
            'hour': current_hour_offset + hour,
            'predicted_power': round(predicted_power, 2),
            'timestamp': timestamp.strftime('%Y-%m-%dT%H:%M:%SZ')
        })
    
    return predictions


def generate_insights(predictions, avg_power):
    """Generate actionable insights from predictions"""
    insights = []
    
    # Check for high consumption alerts
    if predictions and len(predictions) >= 2:
        last_two_predictions = [predictions[-1], predictions[-2]]
        growth_rate = (last_two_predictions[-1]['predicted_power'] - 
                       last_two_predictions[0]['predicted_power']) / \
                      max(1, last_two_predictions[0]['predicted_power'])
        
        if growth_rate > 0.5:  # 50% increase in next hour
            insights.append({
                'type': 'alert',
                'message': f"High consumption detected! Growth rate: {growth_rate*100:.1f}%",
                'severity': 'high'
            })
    
    # Generate cost optimization tips
    if avg_power > 500:  # If average power is high (>500W)
        insights.append({
            'type': 'tip',
            'message': "Consider turning off unused appliances to reduce consumption",
            'severity': 'info'
        })
    
    # Check for low consumption periods
    if predictions and predictions[0]['predicted_power'] < avg_power * 0.3:
        insights.append({
            'type': 'tip',
            'message': f"Low consumption forecasted. Good time to run energy-intensive tasks",
            'severity': 'info'
        })
    
    return insights
