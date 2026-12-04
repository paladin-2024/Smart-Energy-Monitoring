import json
import boto3
import time
from datetime import datetime, timedelta

# DynamoDB setup (using direct connection for simplicity)
dynamodb = boto3.resource('dynamodb')

def lambda_handler(event, context):
    """
    Smart Energy Monitoring - Lambda Function
    
    Process IoT telemetry data and predict next 6 hours power consumption
    using linear regression on AWS Lambda.
    
    Architecture:
    ┌─────────────┐     ┌──────────────┐     ┌────────────────┐
    │  IoT Core   │───▶ │  DynamoDB    │───▶ │  Lambda        │
    │  (ESP32)    │     │  (Telemetry) │     │  (Processing)  │
    └─────────────┘     └──────────────┘     └────────────────┘
    
    Circuit Breaker: Implemented for resilience against DynamoDB failures
    """
    
    # Read configuration from environment variables
    function_name = context.function_name
    table_name = context.environment.get('DYNAMODB_TABLE', 'SmartEnergyTelemetry')
    prediction_window_hours = 6
    
    # --- CIRCUIT BREAKER IMPLEMENTATION ---
    class CircuitBreaker:
        """Simple circuit breaker pattern for AWS Lambda"""
        
        def __init__(self, failure_threshold=5, reset_timeout=30):
            self.failure_threshold = failure_threshold
            self.reset_timeout = reset_timeout
            self.failures = 0
            self.last_failure_time = None
            self.state = 'CLOSED'  # CLOSED, OPEN, HALF_OPEN
        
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
            
            # Log failure
            print(f"Circuit Breaker - {message}")
            print(f"  State: {self.state}, Failures: {self.failures}")
        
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
                    print(f"🚫 Circuit Breaker OPEN - rejecting call")
                    return {
                        'statusCode': 503,
                        'body': json.dumps({
                            'error': 'Service Unavailable',
                            'message': f'Circuit breaker is open. Failures: {self.failures}, Reset timeout: {self.reset_timeout}s',
                            'retry_after_seconds': self.reset_timeout
                        })
                    }
            
            return wrapper
    
    # Initialize circuit breaker
    circuit_breaker = CircuitBreaker(
        failure_threshold=5, 
        reset_timeout=30
    )
    
    @circuit_breaker  # Apply circuit breaker decorator
    def query_telemetry_data():
        """Query recent telemetry data from DynamoDB"""
        print(f"🔍 Querying DynamoDB table: {table_name}")
        
        try:
            # Get recent records (last hour)
            ts_start = datetime.utcnow() - timedelta(hours=1)
            ts_end = datetime.utcnow() + timedelta(minutes=5)
            
            response = dynamodb.Table(table_name).scan(
                FilterExpression='timestamp BETWEEN :start AND :end',
                ExpressionAttributeValues={
                    ':start': {'s': ts_start.strftime('%Y-%m-%dT%H:%M:%S.%fZ')},
                    ':end': {'s': ts_end.strftime('%Y-%m-%dT%H:%M:%SZ')}
                }
            )
            
            print(f"  Found {len(response['Items'])} records")
            
            # Sort by timestamp
            items = sorted(response['Items'], key=lambda x: x.get('timestamp', ''))
            return items
            
        except Exception as e:
            print(f"  Error querying DynamoDB: {str(e)}")
            raise
    
    def calculate_linear_regression(data_points):
        """Calculate linear regression for power consumption prediction"""
        
        if len(data_points) < 2:
            print("  ⚠️  Need at least 2 data points for prediction")
            return 0.0, 0.0
        
        # Extract values (assuming 'power' field exists)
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
    
    def predict_next_hours(intercept, slope):
        """Predict power consumption for next 6 hours"""
        predictions = []
        
        # Current time is at the end of available data
        current_hour_offset = len([x for x in range(100) if x < len(data_points)]) + 1
        
        for hour in range(1, prediction_window_hours + 1):
            predicted_power = intercept + slope * (current_hour_offset + hour)
            predictions.append({
                'hour': current_hour_offset + hour,
                'predicted_power': round(predicted_power, 2),
                'timestamp': datetime.utcnow() + timedelta(hours=hour)
            })
        
        return predictions
    
    def calculate_avg_cost(predictions):
        """Calculate estimated energy cost"""
        total_power = sum(p['predicted_power'] for p in predictions)
        avg_price_per_kwh = 0.12  # $0.12 per kWh (example price)
        total_energy_kwh = total_power / 1000  # Assuming power is in Watts
        estimated_cost = total_energy_kwh * avg_price_per_kwh
        
        return round(estimated_cost, 4)
    
    def calculate_ema(readings, alpha=0.3):
        """Calculate Exponential Moving Average prediction"""
        if not readings:
            return 0
        
        prev_ema = readings[0].get('power', 0)
        for r in reversed(readings[:-1]):
            prev_ema = alpha * r.get('power', 0) + (1 - alpha) * prev_ema
        
        prediction = alpha * readings[-1].get('power', 0) + (1 - alpha) * prev_ema
        return round(prediction, 2)
    
    def get_device_status():
        """Get current device status"""
        try:
            table = dynamodb.Table(table_name)
            # Get latest record to check device health
            response = table.scan(Limit=1)['Items']
            
            if response:
                latest = sorted(response, key=lambda x: x.get('timestamp', ''), reverse=True)[0]
                
                return {
                    'device_id': latest.get('device_id'),
                    'last_seen': latest.get('timestamp'),
                    'status': latest.get('status')
                }
        except Exception as e:
            print(f"  Error getting device status: {str(e)}")
        
        return None
    
    def generate_insights(predictions, avg_power):
        """Generate actionable insights"""
        insights = []
        
        # Check for high consumption alerts
        if predictions and predictions[-1]['predicted_power'] > avg_power * 2:
            insights.append({
                'type': 'alert',
                'message': f"High consumption detected! Predicted peak: {predictions[-1]['predicted_power']}W",
                'severity': 'medium'
            })
        
        # Generate cost optimization tip
        if avg_power > 500:  # If average power is high (>500W)
            insights.append({
                'type': 'tip',
                'message': "Consider turning off unused appliances to reduce consumption",
                'severity': 'info'
            })
        
        return insights
    
    # --- MAIN PROCESSING LOGIC (No duplicate logging!) ---
    
    print("=" * 60)
    print(f"Smart Energy Monitoring - Lambda Function: {function_name}")
    print("=" * 60)
    print(f"Circuit Breaker: failure_threshold={circuit_breaker.failure_threshold}, reset_timeout={circuit_breaker.reset_timeout}s")
    print("-" * 60)
    
    # Get device status first
    device_status = get_device_status()
    if device_status:
        print(f"✅ Device Status: ID={device_status['device_id']}, Last seen: {device_status['last_seen']}")
    
    # Query telemetry data (with circuit breaker protection)
    try:
        telemetry_data = query_telemetry_data()
        
        # Convert timestamps to float for calculation
        data_points = []
        for item in telemetry_data:
            try:
                power_val = float(item.get('power', 0))
                data_points.append({'power': power_val, 'timestamp': item.get('timestamp', '')})
            except (ValueError, TypeError):
                continue
        
        if not data_points:
            return {
                'statusCode': 404,
                'body': json.dumps({
                    'error': 'No telemetry data available',
                    'message': f'No power readings found in table: {table_name}'
                })
            }
        
        # Calculate statistics
        avg_power = sum([d['power'] for d in data_points]) / len(data_points)
        print(f"📊 Data Analysis:")
        print(f"  - Records analyzed: {len(data_points)}")
        print(f"  - Average power: {avg_power:.2f}W")
        
        # Method 1: Linear Regression
        slope, intercept = calculate_linear_regression(data_points)
        
        # Method 2: EMA (for comparison)
        ema_prediction = calculate_ema(data_points)
        
        # Predict using linear regression
        predictions = predict_next_hours(intercept, slope)
        
        # Calculate estimated cost
        estimated_cost = calculate_avg_cost(predictions)
        
        # Generate insights
        insights = generate_insights(predictions, avg_power)
        
        # Format output
        output = {
            'predictions': predictions,
            'method': 'linear_regression',
            'parameters': {
                'intercept': round(intercept, 2),
                'slope': round(slope, 4)
            },
            'ema_prediction': ema_prediction,
            'average_power': round(avg_power, 2),
            'estimated_cost_usd': estimated_cost,
            'insights': insights,
            'device_status': device_status
        }
        
        print("\n" + "=" * 60)
        print("✅ PREDICTION RESULTS:")
        print("=" * 60)
        for i, pred in enumerate(predictions[:3], 1):  # Show first 3 hours
            print(f"\nHour {i}:")
            print(f"  Time: {pred['timestamp'].strftime('%Y-%m-%d %H:%M')}")
            print(f"  Predicted Power: {pred['predicted_power']}W")
        
        if insights:
            print("\n💡 INSIGHTS:")
            for insight in insights[:2]:  # Show top 2 insights
                icon = "⚠️ " if insight['severity'] == 'alert' else "📝"
                print(f"  {icon} {insight['message']}")
        
        return {
            'statusCode': 200,
            'body': json.dumps(output)
        }
        
    except Exception as e:
        # This exception will be caught by circuit breaker
        print(f"\n❌ Error processing telemetry data: {str(e)}")
        import traceback
        traceback.print_exc()
        raise
    
    # --- CIRCUIT BREAKER STATE MANAGEMENT ---
    print(f"\nCircuit Breaker Final State: {circuit_breaker.get_state()}")
    print(f"Total Failures Recorded: {circuit_breaker.failures}")
