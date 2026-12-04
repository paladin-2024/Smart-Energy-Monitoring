#!/usr/bin/env python3
"""
CloudWatch Metrics Definition for Smart Energy Monitoring Lambda

This script generates the CloudWatch metrics definitions that are used
by the Lambda function with the CircuitBreaker pattern.
"""

import json
from datetime import datetime


def get_metrics_definition():
    """Generate CloudWatch metrics definition."""
    
    return {
        "namespace": "EnergyMonitoring/Lambda",
        "metrics": [
            {
                "name": "PowerConsumption",
                "description": "Real-time power consumption in kW",
                "unit": "Kilowatts",
                "dimensions": ["DeviceId", "Environment"],
                "retention_period": 30,  # days
                "aggregated_dimensions": {
                    "5m": [],
                    "1h": [],
                    "6h": [],
                    "day": []
                }
            },
            {
                "name": "Temperature",
                "description": "Device temperature in Celsius",
                "unit": "Celsius",
                "dimensions": ["DeviceId", "Environment"],
                "retention_period": 30,
                "aggregated_dimensions": {
                    "5m": [],
                    "1h": [],
                    "6h": [],
                    "day": []
                }
            },
            {
                "name": "CircuitBreakerState",
                "description": "Circuit breaker state: 1=CLOSED, 2=OPEN, 3=HALF_OPEN",
                "unit": "Count",
                "dimensions": [],
                "retention_period": 7,
                "aggregated_dimensions": {
                    "5m": ["sum"],
                    "1h": ["max"],
                    "6h": []
                }
            },
            {
                "name": "CircuitBreakerFailures",
                "description": "Number of DynamoDB failures since circuit breaker engaged",
                "unit": "Count",
                "dimensions": ["DeviceId"],
                "retention_period": 7,
                "aggregated_dimensions": {
                    "5m": [],
                    "1h": [],
                    "6h": []
                }
            },
            {
                "name": "WriteLatency",
                "description": "DynamoDB write latency in milliseconds",
                "unit": "Milliseconds",
                "dimensions": ["DeviceId", "Environment"],
                "retention_period": 30,
                "aggregated_dimensions": {
                    "5m": ["avg", "p99"],
                    "1h": ["avg", "p95"],
                    "6h": [],
                    "day": []
                }
            },
            {
                "name": "PredictionAccuracy",
                "description": "Model prediction accuracy (MAPE %)",
                "unit": "Percent",
                "dimensions": ["DeviceId", "Environment"],
                "retention_period": 30,
                "aggregated_dimensions": {
                    "5m": [],
                    "1h": [],
                    "6h": []
                }
            },
            {
                "name": "ForecastError",
                "description": "Actual vs predicted power consumption error",
                "unit": "Kilowatts",
                "dimensions": ["DeviceId", "Environment"],
                "retention_period": 30,
                "aggregated_dimensions": {
                    "5m": [],
                    "1h": [],
                    "6h": []
                }
            }
        ]
    }


def get_lambda_layer_config():
    """Generate Lambda layer configuration."""
    
    return {
        "runtime": "python3.9",
        "compatible_architectures": ["x86_64"],
        "description": "Smart Energy Monitoring - Circuit Breaker & Metrics Layer",
        "packages": [
            {
                "name": "circuitbreaker",
                "version": "2.0.1",
                "purpose": "Circuit breaker pattern for DynamoDB resilience"
            },
            {
                "name": "boto3",
                "version": "latest",
                "purpose": "AWS SDK for Python"
            },
            {
                "name": "cloudwatch_metrics",
                "version": "2.17.0",
                "purpose": "CloudWatch metrics publishing"
            }
        ],
        "environment_variables": [
            {"name": "REGION", "value": "us-east-1"},
            {"name": "LAMBDA_EXECUTION_ENV", "value": "EnergyMonitoringFunction"}
        ]
    }


def main():
    """Generate all configuration files."""
    
    metrics = get_metrics_definition()
    layer_config = get_lambda_layer_config()
    
    # Write metrics definition
    with open("metrics-definition.json", "w") as f:
        json.dump(metrics, f, indent=2)
    print(f"Created: metrics-definition.json ({len(json.dumps(metrics))} bytes)")
    
    # Write layer config
    with open("lambda-layer-config.yaml", "w") as f:
        f.write("# Lambda Layer Configuration\n")
        for section in ["runtime", "packages", "environment_variables"]:
            if section in layer_config:
                f.write(f"# {section}\n")
    
    print(f"Created: lambda-layer-config.yaml")
    
    return metrics, layer_config


if __name__ == "__main__":
    main()
