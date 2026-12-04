# Smart Energy Monitoring - ESP32 OTA Updates Guide

## 📋 Overview

This guide covers Over-The-Air (OTA) firmware updates for the ESP32 devices used in the Smart Energy Monitoring System. The OTA update system enables remote firmware deployment without physical access to devices.

## 🔧 OTA Architecture

```
┌─────────────────┐     ┌────────────────────┐     ┌──────────────────┐
│   Development   │     │  Firmware Manager  │     │   ESP32 Devices   │
│     PC          │────▶│    (AWS Lambda)    │────▶│  (IoT Core)      │
│                 │     │                    │     │                  │
│ ┌───────────┐   │     │ ┌─────────────┐    │     │ ┌─────────────┐  │
│ │  Arduino  │   │     │ │ IoT Rule →  │    │     │ │  Boot Mode  │  │
│ │   IDE     │   │     │ │ OTA Endpoint│    │     │ │  Detection  │  │
│ └───────────┘   │     │ └─────────────┘    │     │ └─────────────┘  │
└─────────────────┘     └────────────────────┘     └──────────────────┘
       ▲                              │                       │
       │                              │                       │
       └──────────────────────────────┴───────────────────────┘
                        WiFi/HTTPS Transmission
```

## 📁 OTA Components

### 1. Firmware Build System (`ArduinoIDE`)
Location: `/AI&Cloud/`

The firmware is built using Arduino IDE with ESP32 board support. The build process creates a binary `.bin` file that can be uploaded via OTA.

**Build Command:**
```bash
arduino-cli compile --fqbn esp32:esp32:generic:partition_scheme=ota1_8MB \
  --upload-dir . --build-cache-path ~/.arduino-cli/cache/builds
```

### 2. Lambda Function (AWS IoT Core Integration)
Location: `/AI&Cloud/lambda_function.py`

The AWS IoT Core Lambda function handles:
- Receiving firmware updates via HTTPS POST
- Validating firmware integrity (SHA256 hash check)
- Publishing update notifications to device shadow
- Tracking update progress in DynamoDB

**API Endpoint:** `https://your-iot-endpoint.lambda-url.com/update`

**Request Body Format:**
```json
{
  "firmware": "base64_encoded_firmware_binary",
  "version": "1.0.2",
  "hash": "sha256:abc123..."
}
```

### 3. DynamoDB Schema
Location: `/AI&Cloud/dynamodb_schema.json`

Stores update metadata:
- Update status (pending, in_progress, success, failed)
- Firmware version
- Timestamps
- Device ID associations

## 🚀 OTA Update Flow

### Step 1: Build Firmware
```bash
# Navigate to ArduinoIDE directory
cd /home/nzabanita/projects/Smart-Energy-Monitoring/AI&Cloud

# Build firmware (creates .bin file)
arduino-cli compile --fqbn esp32:esp32:generic:partition_scheme=ota1_8MB \
  -c upload_dir=./upload -c build_cache_path=~/.arduino-cli/cache/builds \
  src/main.ino
```

### Step 2: Upload to AWS IoT Core
```bash
# Use awscli or Lambda function to upload firmware to IoT registry
aws iot create-ota-update \
  --iot-firmware-application-id <YOUR_APP_ID> \
  --payload-type binary \
  --initial-version <VERSION> \
  --http-endpoint https://your-lambda-url.lambda-url.com/update
```

### Step 3: Devices Update Automatically
ESP32 devices connect to IoT Core and automatically download new firmware when:
1. They have a valid AWS certificate
2. WiFi connection is stable
3. Firmware integrity passes hash validation

## 🔐 Security Considerations

### 1. Certificate-Based Authentication
- Each device must have unique X.509 certificates
- Certificates are provisioned via IoT Core
- Firmware updates signed with private key (future enhancement)

### 2. Hash Validation
```python
# Example hash verification in Lambda
import hashlib

def verify_firmware_hash(firmware_binary, expected_hash):
    """Verify firmware integrity using SHA256"""
    import base64
    decoded = base64.b64decode(firmware_binary)
    actual_hash = hashlib.sha256(decoded).hexdigest()
    
    if actual_hash != expected_hash:
        raise ValueError("Firmware hash mismatch - possible tampering!")
    
    return True
```

### 3. Rollback Strategy
- Keep previous firmware version in DynamoDB
- Devices can rollback on boot if new firmware fails to load
- Use `ota_other` partition for old firmware

## 📊 Monitoring Updates

### Check Update Status
```python
# Lambda function tracks update status
def check_update_status(device_id):
    dynamodb = boto3.resource('dynamodb')
    table = dynamodb.Table('SmartEnergyDevices')
    
    response = table.get_item(
        Key={'device_id': device_id},
        ProjectionExpression='device_id, last_update_status, last_update_timestamp'
    )
    
    return response.get('Item')
```

### Grafana Dashboard Integration
Add widgets to monitor:
- Total devices on latest firmware version
- Devices pending update
- Failed update attempts
- Update success rate over time

## 🐛 Troubleshooting

### Common Issues

#### Issue 1: Firmware Not Downloading
**Symptoms:** Device stays on old firmware indefinitely

**Solutions:**
```bash
# Check device boot logs
esptool.py --port /dev/ttyUSB0 read_flash 0x1000 0x10000 > flash_dump.bin

# Verify partition table
esptool.py --port /dev/ttyUSB0 dump_partition_table
```

#### Issue 2: Hash Validation Failures
**Symptoms:** Devices reject firmware updates consistently

**Solutions:**
- Rebuild firmware with clean build cache
- Verify base64 encoding of binary
- Check IoT Core policy allows POST requests

#### Issue 3: Slow OTA Updates
**Symptoms:** Updates take >30 minutes for large binaries

**Solutions:**
```bash
# Increase WiFi signal strength (move AP closer)
# Reduce partition size (from 8MB to 4MB if not needed)
# Use faster network connection (5GHz instead of 2.4GHz)
```

## 📈 Best Practices

1. **Test on Single Device First:** Always test OTA updates on one device before mass deployment

2. **Version Semantics:** Use semantic versioning (e.g., `1.0.0`, `1.0.1`, `1.1.0`)

3. **Update Windows:** Schedule updates during low-activity periods to minimize impact

4. **Monitoring:** Set up alerts for failed updates

5. **Documentation:** Keep changelog of what changed in each version

## 🧪 Testing OTA Updates

### Local Test Setup
```bash
# 1. Build firmware locally
arduino-cli compile --fqbn esp32:esp32:generic ...

# 2. Create test payload
python3 << 'EOF'
import base64
import subprocess

# Build command
result = subprocess.run([
    'arduino-cli', 'compile',
    '--fqbn', 'esp32:esp32:generic',
    '-c', 'upload_dir=./upload'
], cwd='/home/nzabanita/projects/Smart-Energy-Monitoring/AI&Cloud')

# Read binary file and encode
with open('upload/firmware.bin', 'rb') as f:
    firmware = base64.b64encode(f.read()).decode()

print({
    "firmware": firmware,
    "version": "1.0.2",
    "hash": "sha256:" + hashlib.sha256(f.read()).hexdigest()
})
EOF
```

### Rollback Procedure
If OTA update fails:
1. Hard reset device (hold BOOT button while powering on)
2. Device will boot from old partition (`ota_other`)
3. Verify previous firmware still works
4. Diagnose issue and rebuild firmware

## 📝 Related Documentation

- [AWS Setup Guide](./AWS_SETUP.md) - Complete AWS architecture
- [Lambda Function Docs](./lambda_function.py) - AI prediction logic
- [IoT Core Integration](./sketch_aws.ino) - Device-side code

---

**Author:** Smart Energy Monitoring Team  
**Version:** 1.0.0  
**Last Updated:** 2026-04-17
