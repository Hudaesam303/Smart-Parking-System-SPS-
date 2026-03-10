# Automated Parking Elevator System

## Overview

This is an intelligent 3D automated parking system built with Raspberry Pi that can automatically park and retrieve objects using computer vision, weight sensing, and precise mechanical positioning. The system features 12 parking positions across 3 floors with 4 rotational angles each.

## System Architecture

### Hardware Components

#### Sensors

- **Load Cell (HX711)**: Weight detection (20-200g range)
- **OAK-1 Camera**: Computer vision with YOLO object detection
- **IR Sensors (2x)**: Position verification
- **Proximity Sensors (3x)**: Elevation and positioning feedback
- **Gas Sensor**: Emergency safety monitoring

#### Actuators

- **Stepper Motors (3x)**: Precise positioning control
  - Motor 1: Vertical elevation (floor selection)
  - Motor 2: Rotational positioning (angle selection)
  - Motor 3: Depth/length adjustment
- **DC Motor**: Forward/backward platform movement

#### Safety Systems

- Gas detection with emergency stop
- Person detection via AI camera monitoring
- Weight validation
- Position verification sensors

### Software Components

#### Core Technologies

- **Python 3.x**: Main programming language
- **FastAPI**: Modern, high-performance web framework
- **Pydantic**: Data validation and settings management
- **Uvicorn**: ASGI server for FastAPI
- **OpenCV**: Computer vision processing
- **YOLO (Ultralytics)**: Person detection for safety
- **DepthAI**: OAK camera interface
- **RPi.GPIO**: Hardware control
- **Loguru**: Advanced logging system

#### Web Interface Features

- **Interactive API Documentation**: Automatic docs at `/docs` and `/redoc`
- **Data Validation**: Built-in request/response validation
- **Real-time Updates**: Background task processing
- **Modern UI**: Responsive, mobile-friendly interface
- **Type Safety**: Full Python type hint support

## System Operation

### Parking Positions

The system supports 12 predefined parking positions:

| Position | Floor | Angle               |
| -------- | ----- | ------------------- |
| 1-4      | 100   | 0°, 90°, 180°, 270° |
| 5-8      | 200   | 0°, 90°, 180°, 270° |
| 9-12     | 300   | 0°, 90°, 180°, 270° |

### Operation Modes

#### Parking Mode (`is_parking=True`)

1. **Weight Detection**: System monitors load cell for objects (20-200g)
2. **Platform Advance**: DC motor moves platform forward
3. **Position Verification**: IR sensors confirm correct positioning
4. **Safety Check**: Camera monitors for people using YOLO detection
5. **Platform Retraction**: DC motor moves platform backward
6. **Automated Parking**: Stepper motors position object in designated spot

#### Pickup Mode (`is_parking=False`)

1. **Position Navigation**: System moves to specified parking position
2. **Object Retrieval**: Mechanical system retrieves the parked object
3. **Platform Delivery**: DC motor brings object to pickup position

### Safety Features

#### Multi-Layer Safety System

- **Gas Detection**: Continuous monitoring with immediate emergency stop
- **Person Detection**: AI-powered safety monitoring prevents operation when people are detected
- **Weight Validation**: Ensures only objects within safe weight range are processed
- **Position Verification**: Multiple sensors confirm correct positioning
- **Emergency Stops**: System can be halted at any point for safety

## Installation & Setup

### Hardware Requirements

- Raspberry Pi 4 (recommended)
- All sensors and actuators as listed above
- Proper power supply for stepper motors
- Adequate ventilation for gas sensor

### Software Dependencies

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Python dependencies
pip install -r requirements.txt
```

#### Required Python Packages

```
# Core FastAPI framework
fastapi>=0.104.1
uvicorn[standard]>=0.24.0
pydantic>=2.5.0
aiofiles>=23.2.1

# Hardware control and computer vision
RPi.GPIO>=0.7.1
opencv-python>=4.5.0
depthai>=2.20.0
ultralytics>=8.0.0
loguru>=0.7.0
hx711>=1.0.0
pathlib
```

### Web Interface Setup

```bash
# Quick start
pip install fastapi uvicorn pydantic

# Start the web server
python app.py

# Access the interface
# Web UI: http://localhost:8000
# API Docs: http://localhost:8000/docs
```

### GPIO Pin Configuration

#### Stepper Motors

- **Motor 1 (Elevation)**: PUL=16, DIR=20, ENA=21
- **Motor 2 (Rotation)**: PUL=13, DIR=19, ENA=26
- **Motor 3 (Length)**: PUL=18, DIR=23, ENA=24

#### Sensors

- **Proximity Sensors**: PROX1=12, PROX2=25, PROX3=6
- **IR Sensors**: IR1=9, IR2=11
- **Gas Sensor**: GAS=27
- **Load Cell**: SCK=22, DOUT=10

#### DC Motor

- **Control Pins**: IN1=4, IN2=17

### Calibration

#### Load Cell Calibration

1. Adjust `CALIBRATION_FACTOR = 2280` based on known weights
2. Set `TARE_OFFSET = 50000` with empty scale
3. Configure weight limits: `MIN_WEIGHT = 20`, `MAX_WEIGHT = 200`

#### Camera Setup

- Ensure OAK-1 camera is properly connected
- YOLO model (`yolo11n.pt`) should be in the same directory
- Camera will auto-calibrate during first run

## Usage

### Web Interface (Recommended)

```bash
# Start the FastAPI web server
python app.py

# Access the web interface
# Main UI: http://localhost:8000
# API Documentation: http://localhost:8000/docs
# Alternative Docs: http://localhost:8000/redoc
```

#### Web Interface Features

- **OTP-Based Operation**: Enter unique codes for parking/pickup
- **Visual Position Selection**: Interactive grid for 12 parking positions
- **Automatic Mode Detection**: First use = parking, second use = pickup
- **Real-time Status Updates**: Live feedback on operations
- **System Statistics**: Monitor parking occupancy and usage

### API Endpoints

#### Core Operations

- `POST /api/parking` - Submit parking/pickup requests
- `GET /api/status/{otp}` - Check OTP status
- `GET /api/stats` - System statistics
- `GET /api/positions` - Position occupancy status
- `GET /api/health` - Health check

#### Example API Usage

```bash
# Submit parking request
curl -X POST "http://localhost:8000/api/parking" \
     -H "Content-Type: application/json" \
     -d '{"otp": "ABC123", "position": 5}'

# Check system statistics
curl "http://localhost:8000/api/stats"
```

### Direct System Control (Advanced)

```bash
# Parking mode at position 5
python main.py --parking --position 5

# Pickup mode from position 3
python main.py --pickup --position 3
```

## Web Interface & API

### FastAPI Web Interface

The system includes a modern web interface built with FastAPI that provides:

#### User Features

- **OTP-Based Access**: Secure, unique codes for each parking session
- **Visual Interface**: Interactive position selection grid
- **Automatic Mode Detection**:
  - First OTP use = Parking mode
  - Second OTP use = Pickup mode (must use same position)
- **Real-time Feedback**: Live status updates and error handling
- **Mobile Responsive**: Works on phones, tablets, and desktops

#### API Features

- **Automatic Documentation**: Interactive API docs at `/docs`
- **Data Validation**: Built-in request/response validation with Pydantic
- **Background Processing**: Non-blocking operations for hardware control
- **RESTful Design**: Standard HTTP methods and status codes
- **OpenAPI 3.0**: Machine-readable API specification

#### OTP System Logic

```
First Use:  OTP + Position → Parking Mode → Vehicle Stored
Second Use: Same OTP + Same Position → Pickup Mode → Vehicle Retrieved
```

### Configuration Parameters

#### Timing Settings

- `CAMERA_WAIT_TIME = 50`: Seconds to wait when no people detected
- `IR_WAIT_TIME = 50`: IR sensor timeout
- `FLOOR_STEPS = 5`: Steps for floor thickness adjustment
- `LENGTH_STEPS = 10`: Steps for length positioning

#### Safety Thresholds

- Weight range: 20-200 grams
- Person detection confidence: 0.5
- Gas sensor: Digital HIGH triggers emergency stop

## Logging & Monitoring

### Log Configuration

- **Console Output**: Real-time colored logging
- **File Logging**: Rotating logs (10MB, 7-day retention)
- **Log Location**: `parking_system.log`

### Monitoring Features

- Real-time weight readings
- Camera feed with YOLO detection overlay
- System status and error reporting
- Performance metrics (FPS, detection rates)

## Troubleshooting

### Common Issues

#### Hardware Problems

- **Stepper Motor Not Moving**: Check enable pin connections and power supply
- **Load Cell Inaccurate**: Recalibrate using known weights
- **Camera Not Detected**: Verify DepthAI installation and USB connection

#### Software Issues

- **GPIO Already in Use**: Run `GPIO.cleanup()` or restart system
- **YOLO Model Missing**: Ensure `yolo11n.pt` is in project directory
- **Permission Errors**: Run with `sudo` for GPIO access

### Error Codes

- Weight out of range: Check calibration and object weight
- Gas detected: Ensure proper ventilation and check gas sensor
- Position timeout: Verify IR sensor connections and positioning

## Maintenance

### Regular Maintenance

- Clean camera lens weekly
- Calibrate load cell monthly
- Check mechanical alignment quarterly
- Update YOLO model as needed

### System Updates

- Monitor logs for performance degradation
- Update Python dependencies regularly
- Backup configuration settings

## API Reference

### Core Functions

#### Motor Control

- `StepperMotor.rotate_steps(steps, clockwise, delay)`
- `StepperMotor.rotate_degrees(degrees, clockwise, speed_rpm)`
- `move_dc(direction)`: Control DC motor

#### Sensor Reading

- `read_load_cell(hx711)`: Get weight measurement
- `read_camera(pipeline, cam_dir)`: Process camera feed
- `read_gas()`: Check gas sensor status
- `read_ir()`: Read IR sensor states

#### System Operations

- `park_in_place(stepper1, stepper2, stepper3, position)`
- `pickup_from_place(stepper1, stepper2, stepper3, position)`

## Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit changes (`git commit -m 'Add AmazingFeature'`)
4. Push to branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Support

For technical support or questions:

- Check the troubleshooting section
- Review system logs
- Submit issues with detailed error descriptions

## Version History

- **v2.0.0**: FastAPI web interface with automatic API documentation
  - Upgraded from Flask to FastAPI for better performance
  - Added Pydantic data validation and type safety
  - Interactive API documentation at `/docs` and `/redoc`
  - Background task processing for non-blocking operations
  - Enhanced OTP management with JSON database
- **v1.0.0**: Initial release with basic parking/pickup functionality
- **v1.1.0**: Added safety features and improved logging
- **v1.2.0**: Enhanced camera detection and error handling
