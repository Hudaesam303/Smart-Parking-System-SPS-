#!/usr/bin/env python3
"""
Parking System Web Interface
FastAPI server for OTP-based parking system initialization
"""

import json
import os
import threading
import time
from datetime import datetime
from typing import Optional, Dict, List
from pathlib import Path

from fastapi import FastAPI, HTTPException, BackgroundTasks, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator

# Import your main parking system
# Uncomment when integrating with main.py
from system import run_parking_system

# Configuration
OTP_DATABASE_FILE = "otp_database.json"
WEB_INTERFACE_FILE = "index.html"
DEFAULT_PORT = 8000
DEFAULT_HOST = "0.0.0.0"


# Pydantic models for request/response validation
class ParkingRequest(BaseModel):
    otp: str = Field(..., min_length=3, max_length=10, description="OTP code")
    position: int = Field(..., ge=1, le=12, description="Parking position (1-12)")

    @classmethod
    @field_validator("otp")
    def validate_otp(cls, v):
        return v.upper().strip()


class ParkingResponse(BaseModel):
    message: str
    mode: str  # "parking" or "pickup"
    position: int


class ErrorResponse(BaseModel):
    error: str


class OTPStatus(BaseModel):
    position: int
    uses: int
    park_time: str
    pickup_time: Optional[str]
    created: str
    active_session: Optional[Dict] = None


class SystemStats(BaseModel):
    total_otps: int
    parked_vehicles: int
    completed_cycles: int
    active_operations: int
    occupied_positions: Dict[int, str]
    available_positions: List[int]


class PositionInfo(BaseModel):
    position: int
    floor: int
    angle: int
    occupied: bool
    otp: Optional[str]


# FastAPI app initialization
app = FastAPI(
    title="Automated Parking System API",
    description="REST API for OTP-based automated parking and retrieval system",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Serve static files
app.mount("/static", StaticFiles(directory="static"), name="static")


class ParkingSystemManager:
    def __init__(self):
        self.otp_database = self.load_otp_database()
        self.active_sessions = {}

    def load_otp_database(self):
        """Load OTP database from JSON file"""
        if os.path.exists(OTP_DATABASE_FILE):
            try:
                with open(OTP_DATABASE_FILE, "r") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                print(f"Error loading OTP database: {e}")
                return {}
        return {}

    def save_otp_database(self):
        """Save OTP database to JSON file"""
        try:
            with open(OTP_DATABASE_FILE, "w") as f:
                json.dump(self.otp_database, f, indent=2)
        except IOError as e:
            print(f"Error saving OTP database: {e}")

    def process_otp_request(self, otp: str, position: int):
        """
        Process OTP request and determine if it's parking or pickup

        Args:
            otp (str): The OTP code entered by user
            position (int): Selected parking position (1-12)

        Returns:
            dict: Response with success/error status and message
        """
        # Check if OTP exists in database
        if otp in self.otp_database:
            otp_data = self.otp_database[otp]

            # Check if this is the second use (pickup)
            if otp_data["uses"] == 1:
                # Second use - pickup mode
                if otp_data["position"] != position:
                    raise HTTPException(
                        status_code=400,
                        detail=f"OTP was originally parked at position {otp_data['position']}. Please select the correct position for pickup.",
                    )

                # Update usage count
                self.otp_database[otp]["uses"] = 2
                self.otp_database[otp]["pickup_time"] = datetime.now().isoformat()
                self.save_otp_database()

                return {
                    "message": f"Pickup initiated from position {position}. Please wait for your vehicle.",
                    "mode": "pickup",
                    "position": position,
                    "is_parking": False,
                }

            elif otp_data["uses"] >= 2:
                raise HTTPException(
                    status_code=400,
                    detail="This OTP has already been used for both parking and pickup.",
                )

        else:
            # First use - parking mode
            self.otp_database[otp] = {
                "position": position,
                "uses": 1,
                "park_time": datetime.now().isoformat(),
                "pickup_time": None,
                "created": datetime.now().isoformat(),
            }
            self.save_otp_database()

            return {
                "message": f"Parking initiated at position {position}. Please place your vehicle on the platform.",
                "mode": "parking",
                "position": position,
                "is_parking": True,
            }

    async def start_parking_system(self, is_parking: bool, position: int, otp: str):
        """
        Start the parking system in a separate thread

        Args:
            is_parking (bool): True for parking, False for pickup
            position (int): Parking position
            otp (str): OTP code for tracking
        """

        def run_system():
            try:
                print(
                    f"Starting {'parking' if is_parking else 'pickup'} system for OTP: {otp}, Position: {position}"
                )

                # Store active session
                self.active_sessions[otp] = {
                    "mode": "parking" if is_parking else "pickup",
                    "position": position,
                    "start_time": datetime.now().isoformat(),
                    "status": "running",
                }

                # UNCOMMENT THIS LINE WHEN INTEGRATING WITH YOUR MAIN SYSTEM
                run_parking_system(is_parking=is_parking, position=position)

                # For testing purposes, simulate the parking system
                print(
                    f"Simulating {'parking' if is_parking else 'pickup'} operation..."
                )
                time.sleep(5)  # Simulate operation time
                print(f"{'Parking' if is_parking else 'Pickup'} operation completed!")

                # Update session status
                if otp in self.active_sessions:
                    self.active_sessions[otp]["status"] = "completed"
                    self.active_sessions[otp]["end_time"] = datetime.now().isoformat()

            except Exception as e:
                print(f"Error in parking system: {e}")
                if otp in self.active_sessions:
                    self.active_sessions[otp]["status"] = "error"
                    self.active_sessions[otp]["error"] = str(e)

        # Start in separate thread to avoid blocking the web interface
        thread = threading.Thread(target=run_system, daemon=True)
        thread.start()

    def get_otp_status(self, otp: str) -> Optional[Dict]:
        """Get current status of an OTP"""
        otp = otp.upper().strip()

        if otp in self.otp_database:
            otp_data = self.otp_database[otp].copy()

            # Add active session info if available
            if otp in self.active_sessions:
                otp_data["active_session"] = self.active_sessions[otp]

            return otp_data

        return None

    def get_system_stats(self) -> Dict:
        """Get overall system statistics"""
        total_otps = len(self.otp_database)
        parked_vehicles = len(
            [otp for otp, data in self.otp_database.items() if data["uses"] == 1]
        )
        completed_cycles = len(
            [otp for otp, data in self.otp_database.items() if data["uses"] >= 2]
        )
        active_operations = len(self.active_sessions)

        # Position occupancy
        occupied_positions = {}
        for otp, data in self.otp_database.items():
            if data["uses"] == 1:  # Currently parked
                occupied_positions[data["position"]] = otp

        return {
            "total_otps": total_otps,
            "parked_vehicles": parked_vehicles,
            "completed_cycles": completed_cycles,
            "active_operations": active_operations,
            "occupied_positions": occupied_positions,
            "available_positions": [
                i for i in range(1, 13) if i not in occupied_positions
            ],
        }


# Initialize the parking system manager
parking_manager = ParkingSystemManager()


@app.get("/", response_class=HTMLResponse)
async def read_root():
    """Serve the main web interface"""
    try:
        # Load the HTML file
        html_file = Path(__file__).parent / WEB_INTERFACE_FILE
        if html_file.exists():
            with open(html_file, "r") as f:
                return HTMLResponse(content=f.read())
        else:
            # Fallback HTML
            return HTMLResponse(
                content="""
            <!DOCTYPE html>
            <html><body>
            <h1>Parking System Interface</h1>
            <p>HTML interface file not found. Please ensure 'index.html' exists.</p>
            <p>Visit <a href="/docs">/docs</a> for API documentation.</p>
            </body></html>
            """
            )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error loading interface: {e}")


@app.post("/api/parking", response_model=ParkingResponse)
async def handle_parking_request(
    request: ParkingRequest, background_tasks: BackgroundTasks
):
    """Handle parking/pickup requests"""
    try:
        # Process the request
        result = parking_manager.process_otp_request(request.otp, request.position)

        # Start parking system in background
        background_tasks.add_task(
            parking_manager.start_parking_system,
            result["is_parking"],
            result["position"],
            request.otp,
        )

        return ParkingResponse(
            message=result["message"], mode=result["mode"], position=result["position"]
        )

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error processing parking request: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/api/status/{otp}", response_model=OTPStatus)
async def get_otp_status(otp: str):
    """Get status of a specific OTP"""
    status = parking_manager.get_otp_status(otp)

    if status:
        return OTPStatus(**status)
    else:
        raise HTTPException(status_code=404, detail="OTP not found")


@app.get("/api/stats", response_model=SystemStats)
async def get_system_stats():
    """Get overall system statistics"""
    return SystemStats(**parking_manager.get_system_stats())


@app.get("/api/positions", response_model=List[PositionInfo])
async def get_position_status():
    """Get status of all parking positions"""
    stats = parking_manager.get_system_stats()

    positions = []
    for i in range(1, 13):
        floor = ((i - 1) // 4) + 1
        angle = ((i - 1) % 4) * 90

        position_info = PositionInfo(
            position=i,
            floor=floor,
            angle=angle,
            occupied=i in stats["occupied_positions"],
            otp=stats["occupied_positions"].get(i, None),
        )
        positions.append(position_info)

    return positions


@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "database_loaded": len(parking_manager.otp_database) >= 0,
        "active_sessions": len(parking_manager.active_sessions),
    }


# Error handlers
@app.exception_handler(404)
async def not_found_handler(request, exc):
    return JSONResponse(status_code=404, content={"error": "Endpoint not found"})


@app.exception_handler(500)
async def internal_error_handler(request, exc):
    return JSONResponse(status_code=500, content={"error": "Internal server error"})


def main():
    """Main function to run the web server"""
    import uvicorn

    print("=" * 60)
    print("🚗 Automated Parking System FastAPI Interface")
    print("=" * 60)
    print(f"Starting server on http://{DEFAULT_HOST}:{DEFAULT_PORT}")
    print(f"OTP Database: {OTP_DATABASE_FILE}")
    print("Available endpoints:")
    print("  GET  /                    - Web interface")
    print("  GET  /docs               - Interactive API documentation")
    print("  GET  /redoc              - Alternative API documentation")
    print("  POST /api/parking         - Submit parking/pickup request")
    print("  GET  /api/status/<otp>    - Get OTP status")
    print("  GET  /api/stats           - Get system statistics")
    print("  GET  /api/positions       - Get position status")
    print("  GET  /api/health          - Health check")
    print("=" * 60)

    # Start the FastAPI server with Uvicorn
    uvicorn.run(
        "app:app",
        host=DEFAULT_HOST,
        port=DEFAULT_PORT,
        reload=False,
        workers=1,
        log_level="info",
    )


if __name__ == "__main__":
    main()
