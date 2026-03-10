import sys
import time
import RPi.GPIO as GPIO
from hx711 import HX711
from loguru import logger
import cv2 as cv
import depthai as dai
from pathlib import Path
from ultralytics import YOLO

# Configure loguru
logger.remove()  # Remove default handler
logger.add(
    sys.stderr,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
)
logger.add(
    "parking_system.log",
    rotation="10 MB",
    retention="7 days",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
)


# GPIO pins
# Stepper motors
MOTOR1_PUL = 16
MOTOR1_DIR = 20
MOTOR1_ENA = 21
MOTOR2_PUL = 13
MOTOR2_DIR = 19
MOTOR2_ENA = 26
MOTOR3_PUL = 18
MOTOR3_DIR = 23
MOTOR3_ENA = 24
# Proximity
PROX1 = 12
PROX2 = 25
PROX3 = 6
# DC Motor
IN1 = 4
IN2 = 17
# ENA = 12
# Gas
GAS = 27
# Load cell
LOAD_CELL_SCK = 22
LOAD_CELL_DOUT = 10
MIN_WEIGHT = 60
MAX_WEIGHT = 100
CALIBRATION_FACTOR = 167  # Adjust this number to get correct weight
TARE_OFFSET = 68539  # Zero point (measure with empty scale)
# IR
IR1 = 9
IR2 = 11
# AI
model = YOLO("yolo11n.pt")
CAMERA_WAIT_TIME = 10
IR_WAIT_TIME = 50
FLOOR_STEPS = 500  # Number of steps to move the stepper motor for floor thickness
LENGTH_STEPS = 500  # Number of steps to move the stepper motor for length adjustment

POSITIONS = {
    1: (1600, 0),
    2: (1600, 90),
    3: (1600, 180),
    4: (1600, 270),
    5: (3000, 0),
    6: (3000, 90),
    7: (3000, 180),
    8: (3000, 270),
    9: (4600, 0),
    10: (4600, 90),
    11: (4600, 180),
    12: (4600, 270),
}


def setup_gpio():
    GPIO.cleanup()
    GPIO.setmode(GPIO.BCM)
    # Stepper motors
    GPIO.setup(MOTOR1_PUL, GPIO.OUT)
    GPIO.setup(MOTOR1_DIR, GPIO.OUT)
    GPIO.setup(MOTOR1_ENA, GPIO.OUT)
    GPIO.setup(MOTOR2_PUL, GPIO.OUT)
    GPIO.setup(MOTOR2_DIR, GPIO.OUT)
    GPIO.setup(MOTOR2_ENA, GPIO.OUT)
    GPIO.setup(MOTOR3_PUL, GPIO.OUT)
    GPIO.setup(MOTOR3_DIR, GPIO.OUT)
    GPIO.setup(MOTOR3_ENA, GPIO.OUT)
    # Proximity
    GPIO.setup(PROX1, GPIO.IN)
    GPIO.setup(PROX2, GPIO.IN)
    GPIO.setup(PROX3, GPIO.IN)
    # IR
    GPIO.setup(IR1, GPIO.IN)
    GPIO.setup(IR2, GPIO.IN)
    # Gas
    GPIO.setup(GAS, GPIO.IN)
    # Load cell
    GPIO.setup(LOAD_CELL_DOUT, GPIO.OUT)
    GPIO.setup(LOAD_CELL_SCK, GPIO.IN)
    # DC
    GPIO.setup(IN1, GPIO.OUT)
    GPIO.setup(IN2, GPIO.OUT)


def cleanup_and_exit():
    """Clean up GPIO on exit"""
    logger.info("Cleaning up GPIO...")
    GPIO.cleanup()
    sys.exit(0)


def setup_load_cell():
    """Initialize HX711 load cell"""
    hx711 = HX711(
        dout_pin=LOAD_CELL_DOUT, pd_sck_pin=LOAD_CELL_SCK, channel="A", gain=64
    )
    hx711.reset()
    return hx711


def calculate_weight(measures):
    """Convert raw measurements to weight in grams"""
    if measures and len(measures) >= 1:
        # Use first value from the 4-value array
        raw_value = measures[0]
        weight = (raw_value - TARE_OFFSET) / CALIBRATION_FACTOR
        return weight
    return 0


def read_load_cell(hx711):
    measures = hx711.get_raw_data()
    if measures:
        weight = calculate_weight(measures)
        logger.debug(f"Raw={measures[0]}, Weight={weight:.1f}g")
        return weight


def measure_weight(hx711):
    """Measure weights from the load cell"""
    weight = 0
    for _ in range(5):
        w = read_load_cell(hx711)
        if w is not None:
            weight += w
        time.sleep(0.1)
    return weight / 5


def forward():
    GPIO.output(IN1, GPIO.HIGH)
    GPIO.output(IN2, GPIO.LOW)


def backward():
    GPIO.output(IN1, GPIO.LOW)
    GPIO.output(IN2, GPIO.HIGH)


def stop():
    GPIO.output(IN1, GPIO.LOW)
    GPIO.output(IN2, GPIO.LOW)


def move_dc(direction):
    if direction == "forward":
        forward()
    else:
        backward()
    time.sleep(2)
    stop()


def create_pipeline():
    """Create DepthAI pipeline for OAK-1 camera"""
    # Create pipeline
    pipeline = dai.Pipeline()

    # Define source and output
    camRgb = pipeline.create(dai.node.ColorCamera)
    xout = pipeline.create(dai.node.XLinkOut)

    xout.setStreamName("rgb")

    # Properties
    camRgb.setPreviewSize(640, 480)
    camRgb.setResolution(dai.ColorCameraProperties.SensorResolution.THE_1080_P)
    camRgb.setInterleaved(False)
    camRgb.setColorOrder(dai.ColorCameraProperties.ColorOrder.BGR)
    camRgb.setFps(30)

    # Linking
    camRgb.preview.link(xout.input)

    return pipeline


def setup_camera():
    # Camera directory
    cam_dir = Path(__file__).parent / "camera"
    cam_dir.mkdir(exist_ok=True)
    cam_dir = str(cam_dir)

    # Create pipeline
    pipeline = create_pipeline()
    return pipeline, cam_dir


def read_camera(pipeline, cam_dir):
    # Connect to device and start pipeline
    with dai.Device(pipeline) as device:
        logger.info(f"Connected to OAK-1 camera: {device.getDeviceName()}")

        # Get output queue
        q = device.getOutputQueue(name="rgb", maxSize=4, blocking=False)

        i = 0
        last_person_time = time.time()  # Track last detection time
        prev_time = time.time()  # For FPS calculation
        fps = 0
        while True:
            # Get the latest frame
            inRgb = q.get()  # blocking call, will wait until a new data has arrived

            if inRgb is None:
                logger.error("Failed to capture image")
                break

            # Convert to opencv format
            frame = inRgb.getCvFrame()

            if frame is None:
                continue

            # Flip the frame horizontally (mirror effect)
            frame = cv.flip(frame, 1)

            # FPS calculation
            current_time = time.time()
            fps = 1.0 / (current_time - prev_time)
            prev_time = current_time

            # Draw FPS on frame
            cv.putText(
                frame,
                f"FPS: {fps:.2f}",
                (10, 30),
                cv.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 255, 0),
                2,
            )

            # Display original frame
            cv.imshow("Camera", frame)
            i += 1

            # Run YOLO detection
            results = model(frame, conf=0.5, classes=[0], verbose=False)
            result = results[0]
            img_result = result.plot()

            # Display YOLO results
            cv.imshow("YOLO", img_result)

            boxes = result.boxes.data
            if boxes.shape[0] > 0:
                last_person_time = time.time()  # Reset timer if person detected

            if time.time() - last_person_time > CAMERA_WAIT_TIME:
                print(f"No persons detected for {CAMERA_WAIT_TIME} seconds, exiting...")
                break

            # Save images every 30 frames
            if i % 30 == 0:
                cv.imwrite(f"{cam_dir}/image.jpg", frame)
                cv.imwrite(f"{cam_dir}/yolo.jpg", img_result)

            # Wait for 1 ms and check if 'q' is pressed
            if cv.waitKey(1) & 0xFF == ord("q"):
                break

    # Cleanup
    cv.destroyAllWindows()
    logger.info("Camera released and windows closed")


def read_ir():
    """Read IR sensor states"""
    try:
        ir1_state = GPIO.input(IR1)
        ir2_state = GPIO.input(IR2)
        return not ir1_state, not ir2_state
    except Exception as e:
        logger.error(f"Error reading IR sensors: {e}")
        return False, False


def check_position():
    # start_time = time.time()
    while True:
        ir1_state, ir2_state = read_ir()
        if ir1_state or ir2_state:
            return True
        # if time.time() - start_time > IR_WAIT_TIME:
        #     print(f"IR sensors not triggered within {IR_WAIT_TIME} seconds, exiting...")
        #     return False


class StepperMotor:
    def __init__(self, step_pin=18, dir_pin=19, enable_pin=20, steps_per_rev=1600):
        """
        Initialize stepper motor controller

        Args:
            step_pin: GPIO pin for step signal (PUL+)
            dir_pin: GPIO pin for direction signal (DIR+)
            enable_pin: GPIO pin for enable signal (ENA+)
            steps_per_rev: Steps per full revolution (set by driver switches)
        """
        self.step_pin = step_pin
        self.dir_pin = dir_pin
        self.enable_pin = enable_pin
        self.steps_per_rev = steps_per_rev

        # Initialize pins
        GPIO.output(self.step_pin, GPIO.LOW)
        GPIO.output(self.dir_pin, GPIO.LOW)
        GPIO.output(self.enable_pin, GPIO.LOW)  # LOW = enabled

        logger.info(f"Stepper motor initialized - {steps_per_rev} steps/revolution")

    def enable(self):
        """Enable the motor (allows movement)"""
        GPIO.output(self.enable_pin, GPIO.LOW)
        logger.debug("Motor enabled")

    def disable(self):
        """Disable the motor (saves power, motor can free-spin)"""
        GPIO.output(self.enable_pin, GPIO.HIGH)
        logger.debug("Motor disabled")

    def set_direction(self, clockwise=True):
        """
        Set rotation direction

        Args:
            clockwise: True for clockwise, False for counter-clockwise
        """
        GPIO.output(self.dir_pin, GPIO.HIGH if clockwise else GPIO.LOW)

    def step_once(self, delay=0.001):
        """
        Execute one step

        Args:
            delay: Time between step pulses (controls speed)
        """
        GPIO.output(self.step_pin, GPIO.HIGH)
        time.sleep(delay)
        GPIO.output(self.step_pin, GPIO.LOW)
        time.sleep(delay)

    def rotate_steps(self, steps, clockwise=True, delay=0.001):
        """
        Rotate specified number of steps

        Args:
            steps: Number of steps to move
            clockwise: Direction of rotation
            delay: Speed control (smaller = faster)
        """
        self.enable()
        self.set_direction(clockwise)

        logger.debug(
            f"Moving {steps} steps {'clockwise' if clockwise else 'counter-clockwise'}"
        )

        for i in range(abs(steps)):
            self.step_once(delay)

            # Progress indicator for long moves
            if steps > 100 and i % (steps // 10) == 0:
                logger.debug(f"Progress: {(i / steps) * 100:.0f}%")

    def rotate_degrees(self, degrees, clockwise=True, speed_rpm=20):
        """
        Rotate specified degrees

        Args:
            degrees: Degrees to rotate
            clockwise: Direction of rotation
            speed_rpm: Speed in RPM
        """
        steps = int((abs(degrees) / 360) * self.steps_per_rev)
        delay = 60 / (
            speed_rpm * self.steps_per_rev * 2
        )  # Calculate delay for desired RPM

        logger.debug(f"Rotating {degrees}° at {speed_rpm} RPM ({steps} steps)")
        self.rotate_steps(steps, clockwise, delay)

    def rotate_continuous(self, clockwise=True, speed_rpm=20, duration=5):
        """
        Rotate continuously for specified duration

        Args:
            clockwise: Direction of rotation
            speed_rpm: Speed in RPM
            duration: Time to run in seconds
        """
        self.enable()
        self.set_direction(clockwise)
        delay = 60 / (speed_rpm * self.steps_per_rev * 2)
        end_time = time.time() + duration

        logger.debug(f"Rotating continuously for {duration}s at {speed_rpm} RPM")

        try:
            while time.time() < end_time:
                self.step_once(delay)
        except KeyboardInterrupt:
            logger.info("\nStopped by user")


def read_proximity(proximity_sensor):
    return GPIO.input(proximity_sensor)


def park_in_place(stepper1, stepper2, stepper3, position):
    is_elevation_correct = False
    floor, angle = POSITIONS[position]
    logger.info(f"Park car at floot {floor} and angle {angle}")
    logger.info("Moving motor 1 up")
    stepper1.rotate_steps(floor + FLOOR_STEPS, True)
    logger.info("Rotate motor 2")
    stepper2.rotate_degrees(angle, True)
    logger.info("Moving motor 3 forward")
    stepper3.rotate_steps(LENGTH_STEPS, True)
    logger.info("Moving motor 1 down")
    stepper1.rotate_steps(FLOOR_STEPS * 2, False)
    logger.info("Moving motor 3 backward")
    stepper3.rotate_steps(LENGTH_STEPS, False)
    logger.info("Moving motor 1 down")
    stepper1.rotate_steps(floor + FLOOR_STEPS - FLOOR_STEPS * 2, False)


def pickup_from_place(stepper1, stepper2, stepper3, position):
    floor, angle = POSITIONS[position]
    logger.info(f"Pickup car at floot {floor} and angle {angle}")
    logger.info("Moving motor 1 up")
    stepper1.rotate_steps(floor - FLOOR_STEPS * 2, True)
    logger.info("Rotating motor 2")
    stepper2.rotate_degrees(angle, True)
    logger.info("Moving motor 3 forward")
    stepper3.rotate_steps(LENGTH_STEPS, True)
    logger.info("Moving motor 1 down")
    stepper1.rotate_steps(FLOOR_STEPS * 3, False)
    logger.info("Moving motor 3 backward")
    stepper3.rotate_steps(LENGTH_STEPS, False)
    logger.info("Moving motor 1 down")
    stepper1.rotate_steps(floor + FLOOR_STEPS, False)


def setup_stepper_motors():
    stepper1 = StepperMotor(
        step_pin=MOTOR1_PUL,
        dir_pin=MOTOR1_DIR,
        enable_pin=MOTOR1_ENA,
        steps_per_rev=1600,
    )
    stepper2 = StepperMotor(
        step_pin=MOTOR2_PUL,
        dir_pin=MOTOR2_DIR,
        enable_pin=MOTOR2_ENA,
        steps_per_rev=1600,
    )
    stepper3 = StepperMotor(
        step_pin=MOTOR3_PUL,
        dir_pin=MOTOR3_DIR,
        enable_pin=MOTOR3_ENA,
        steps_per_rev=1600,
    )
    return stepper1, stepper2, stepper3


def read_gas():
    """Read the gas sensor digital state"""
    return not GPIO.input(GAS)


def run_parking_system(is_parking=True, position=1):
    # cleanup_and_exit()
    setup_gpio()
    logger.info("GPIO setup complete")
    hx711 = setup_load_cell()
    logger.info("Load cell initialized")
    logger.info("Reading weights... (Ctrl+C to stop)")
    pipeline, cam_dir = setup_camera()
    logger.info("Camera pipeline created")
    is_position_correct = False
    stepper1, stepper2, stepper3 = setup_stepper_motors()
    logger.info("Stepper motors initialized and enabled")
    has_gas = False  # Start gas sensor monitoring thread
    logger.info("All systems initialized")

    while True:
        has_gas = read_gas()
        if has_gas:
            logger.warning("Gas detected! Emergency stop - breaking loop for safety")
            break
        if is_parking:
            try:
                weight = measure_weight(hx711)
                has_gas = read_gas()
                if has_gas:
                    logger.warning("Gas detected! Emergency stop during weight reading")
                    break
                time.sleep(1)
                if weight is not None:
                    logger.info(f"Weight: {weight:.1f}g")
                    if MAX_WEIGHT > weight > MIN_WEIGHT:
                        logger.info("Gate is opening")
                        move_dc("forward")
                        has_gas = read_gas()
                        if has_gas:
                            logger.warning(
                                "Gas detected! Emergency stop after moving forward"
                            )
                            break
                        logger.info("Wait for car to be in position")
                        is_position_correct = check_position()
                        has_gas = read_gas()
                        if has_gas:
                            logger.warning(
                                "Gas detected! Emergency stop after position check"
                            )
                            break
                        if is_position_correct:
                            read_camera(pipeline, cam_dir)
                            has_gas = read_gas()
                            if has_gas:
                                logger.warning(
                                    "Gas detected! Emergency stop after camera read"
                                )
                                break
                            logger.info("Closing the gate")
                            move_dc("backward")
                            has_gas = read_gas()
                            if has_gas:
                                logger.warning(
                                    "Gas detected! Emergency stop after moving backward"
                                )
                                break
                            logger.info("Start parking the car")
                            park_in_place(stepper1, stepper2, stepper3, position)
                            has_gas = read_gas()
                            if has_gas:
                                logger.warning(
                                    "Gas detected! Emergency stop after parking"
                                )
                                break
                            break
            except KeyboardInterrupt:
                logger.info("Stopped by user")
                break
            except Exception as e:
                logger.error(f"Error reading load cell: {e}")
                break
        else:
            pickup_from_place(stepper1, stepper2, stepper3, position)
            has_gas = read_gas()
            if has_gas:
                logger.warning("Gas detected! Emergency stop after pickup")
                break
            move_dc("forward")
            has_gas = read_gas()
            if has_gas:
                logger.warning("Gas detected! Emergency stop after moving forward")
                break
            break
    cleanup_and_exit()


if __name__ == "__main__":
    run_parking_system(is_parking=True, position=1)
