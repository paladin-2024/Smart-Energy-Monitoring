# 🚀 Smart Energy Monitoring System - Complete Deployment Guide

## 📋 Table of Contents

1. [Quick Start](#-quick-start)
2. [Prerequisites](#prerequisites)
3. [Local Development Setup](#-local-development-setup)
4. [AWS Cloud Setup](#aws-cloud-setup)
5. [Hardware Deployment](#hardware-deployment)
6. [Monitoring & Debugging](#monitoring--debugging)
7. [Troubleshooting](#troubleshooting)

---

## 🎯 Quick Start

```bash
# Clone repository (if not already done)
cd /home/nzabanita/projects/Smart-Energy-Monitoring

# Install Python dependencies
pip3 install -r requirements.txt

# Create .env file with AWS credentials
cp .env.example .env
# Edit .env with your AWS access_key_id, secret_access_key, region

# Start Grafana Cloud integration (optional)
./start_grafana.sh

# View live telemetry from AWS Lambda
python3 AI&Cloud/view_predictions.py
```

---

## 📦 Prerequisites

### Required Software

| Component | Minimum Version | Purpose |
|-----------|-----------------|---------|
| **Python** | 3.9+ | Core application logic |
| **pip** | 21.0+ | Package management |
| **Git** | 2.30+ | Version control |
| **AWS CLI v2** | 2.0+ | Cloud service interaction |
| **Arduino IDE** | 2.x+ | ESP32 firmware development |

### Hardware Requirements

- Raspberry Pi (3B+/4/5) for local testing
- ESP32 Development Board x1-10
- Power supply: 5V USB (for ESP32)
- WiFi Module (ESP32 has built-in)

---

## 💻 Local Development Setup

### Step 1: Install Python Dependencies

```bash
cd /home/nzabanita/projects/Smart-Energy-Monitoring

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Verify installation
python3 -c "import requests, numpy, pandas; print('✓ Dependencies installed')"
```

### Step 2: Configure AWS Credentials

```bash
# Option A: Use IAM role (recommended for EC2)
# No action needed if running on EC2 with proper IAM role

# Option B: Use credentials file
aws configure set aws_access_key_id YOUR_ACCESS_KEY_ID
aws configure set aws_secret_access_key YOUR_SECRET_KEY
aws configure set default.region ap-south-1  # Change to your region

# Or create .env file
cp AI&Cloud/.env.example AI&Cloud/.env
nano AI&Cloud/.env  # Edit with your credentials
```

### Step 3: Install AWS IoT SDK (Optional)

```bash
pip install awsiotdeviceadvisor boto3 botocore jmespath
```

---

## ☁️ AWS Cloud Setup

### Option A: Deploy via Terraform

```bash
cd /home/nzabanita/projects/Smart-Energy-Monitoring

# Initialize Terraform
terraform init

# Validate configuration
terraform validate

# Plan deployment
terraform plan -out=tfplan

# Apply to AWS
terraform apply tfplan
```

### Option B: Manual Deployment (Step-by-Step)

#### 1. Set Up AWS Account

```bash
# Login to AWS Console
aws sso login  # Or use existing credentials

# Create IAM Role for IoT Lambda
aws iam create-role \
  --role-name SmartEnergyLambdaRole \
  --assume-role-policy-document file://AI&Cloud/iam-lambda.json
```

#### 2. Deploy DynamoDB Tables

```bash
cd AI&Cloud

# Provision Telemetry Table
aws dynamodb create-table \
  --table-name SmartEnergyTelemetry \
  --key-schema "AttributeName=device_id,KeyType=HASH" \
  --attribute-definations "AttributeName=device_id,AttributeType=S" \
  --billing-mode PAY_PER_REQUEST

# Provision Device Status Table  
aws dynamodb create-table \
  --table-name SmartEnergyDevices \
  --key-schema "AttributeName=device_id,KeyType=HASH" \
  --attribute-definations "AttributeName=device_id,AttributeType=S" \
  --billing-mode PAY_PER_REQUEST
```

#### 3. Deploy AWS IoT Core

```bash
# Create IoT Core registry (if not exists)
aws iot create-thing-type \
  --thing-type-name EnergyMonitor \
  --attribute-names "serialNumber,powerConsumption,batteryLevel"

# Provision device certificates (for 10 devices)
for i in {1..10}; do
  aws iot create-keys-and-certificate \
    --certificate-payload $(aws iot create-keys-and-certificate | jq -r .certificatePayload)
done
```

#### 4. Deploy Lambda Function

```bash
# Package Lambda function
cd AI&Cloud
zip -r smart_energy_ai.zip lambda_function.py requirements.txt dynamodb_schema.json

# Upload to AWS S3 (Lambda deployment package location)
aws s3 cp smart_energy_ai.zip s3://your-bucket-name/smart-energy-ai.zip \
  --region ap-south-1

# Update Lambda function configuration
aws lambda update-function-code \
  --function-name SmartEnergyMonitoringAI \
  --s3-bucket your-bucket-name \
  --s3-object-key smart-energy-ai.zip \
  --region ap-south-1
```

#### 5. Set Up IoT Core Rules

```bash
# Create rule for incoming telemetry data
aws iot put-rule \
  --name "EnergyDataIngestionRule" \
  --description "Route energy telemetry to Lambda function" \
  --rule-specification '
    {
      "sql": "SELECT * FROM energy/monitor",
      "actions": [
        {
          "type": "AWS-IoT",
          "configuration": {
            "actionType": "Invoke-AWS-Lambda",
            "lambdaARN": "arn:aws:lambda:ap-south-1:YOUR_ACCOUNT_ID:functionname"
          }
        }
      ]
    }
  '

# Create rule for sending predictions back to devices
aws iot put-rule \
  --name "EnergyPredictionsRule" \
  --description "Route AI predictions to IoT Core topic" \
  --rule-specification '
    {
      "sql": "SELECT * FROM energy/predictions",
      "actions": [
        {
          "type": "AWS-IoT",
          "configuration": {
            "actionType": "Publish-To-Topic",
            "topic": "energy/predictions"
          }
        }
      ]
    }
  '
```

---

## 🖥️ Hardware Deployment

### Step-by-Step ESP32 Setup

#### 1. Prepare Development Environment

```bash
# Install Arduino IDE extension for ESP32
# 1. Open Arduino IDE
# 2. Extensions → Search "ESP32 by Espressif"
# 3. Install "ESP32 by Espressif Systems"

# Or use arduino-cli:
apt install arduino-cli
arduino-cli config init --fqbn-archives /path/to/boards_packages_index.json
```

#### 2. Configure ArduinoIDE Project

```bash
cd /home/nzabanita/projects/Smart-Energy-Monitoring/AI&Cloud

# Edit sketch_aws.ino with your WiFi credentials:
nano sketch_aws.ino

# Update these lines:
# String wifi_ssid = "YOUR_WIFI_SSID";
# String wifi_password = "YOUR_WIFI_PASSWORD";
```

#### 3. Compile and Upload to ESP32

```bash
cd /home/nzabanita/projects/Smart-Energy-Monitoring/AI&Cloud

# Connect ESP32 via USB (use arduino-cli if Arduino IDE doesn't work)
arduino-cli compile \
  --fqbn esp32:esp32:generic:partition_scheme=ota1_8MB \
  -c upload_port=/dev/ttyUSB0 \
  src/main.ino
```

#### 4. Verify ESP32 Connection

```bash
# Check if ESP32 appears in /dev directory
ls /dev/ttyUSB*

# View serial output (if connected)
screen /dev/ttyUSB0 115200
```

---

## 📊 Monitoring & Debugging

### Real-Time Telemetry Viewer

```bash
cd AI&Cloud
python3 view_predictions.py
```

This will display:
- Live power consumption readings
- AI predictions for next 6 hours
- Temperature data from Open-Meteo API
- Device status

### Grafana Dashboard Setup

```bash
# Install Grafana (on separate server/EC2)
sudo apt install grafana

# Configure Grafana Cloud data source
# 1. Add data source: Infinity Plugin
# 2. Enter AWS IoT Core endpoint URL
# 3. Authenticate with IAM role

# Import Smart Energy Dashboard
curl -H "Content-Type: application/json" \
  -X POST http://localhost:3000/api/dashboards/import \
  --data-binary @AI&Cloud/grafana-dashboard.json
```

### CloudWatch Logs Viewer

```bash
# View Lambda function logs
aws cloudwatch get-log-events \
  --log-group-name /aws/lambda/SmartEnergyMonitoringAI \
  --log-stream-name latest --order-by TimeDescending

# Set up CloudWatch log retention
aws logs put-retention-policy \
  --log-group /aws/lambda/SmartEnergyMonitoringAI \
  --retention-days 30
```

---

## 🐛 Troubleshooting

### Common Issues & Solutions

#### Issue: "Connection refused" when running Python scripts

**Solution:** Check if Grafana Cloud or IoT Core endpoint is reachable
```bash
# Test connectivity to AWS IoT Core endpoint
curl -v https://your-iot-endpoint.lambda-url.com/test

# Verify security group allows HTTPS (443)
aws ec2 describe-security-groups --group-ids sg-xxxxx
```

#### Issue: Lambda function fails with permission errors

**Solution:** Update IAM role policy
```bash
aws iam update-assumed-role-policy \
  --role-name SmartEnergyLambdaRole \
  --policy-name AWSLambdaBasicExecutionRole \
  --policy-document file://AI&Cloud/iam-lambda.json
```

#### Issue: ESP32 firmware doesn't upload via OTA

**Solution:** Check partition scheme
```bash
# Verify ESP32 flash mode
esptool.py --port /dev/ttyUSB0 read_flash 0x10000 0x100 0x0

# Flash new partition table if needed
esptool.py --port /dev/ttyUSB0 write_flash \
  -z upload/partition-table.bin 0x8000
```

---

## 📚 Additional Resources

- [AWS IoT Core Documentation](https://docs.aws.amazon.com/iot/latest/dg/)
- [Arduino ESP32 Guide](https://docs.espressif.com/projects/arduino-esp32/)
- [Grafana Cloud Infinity Plugin](https://grafana.com/grafana/plugins/infinitydatasource/)

---

## 🤝 Contributing

To contribute to this project:
1. Fork the repository
2. Create a feature branch
3. Submit a pull request with your changes

---

**Project:** Smart Energy Monitoring System  
**Version:** 1.0.0  
**Last Updated:** 2026-04-17  
