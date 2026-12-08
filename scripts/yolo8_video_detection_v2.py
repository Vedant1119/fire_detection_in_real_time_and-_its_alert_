import cv2
from ultralytics import YOLO
import time
import os
import json
import threading
import base64
import torch
from flask_socketio import SocketIO # Import SocketIO for type hinting and clarity

# Import the email sending function from your separate script
# IMPORTANT: Ensure 'email_sender_script.py' is in the same directory as this script,
# or in your Python path.
from email_sender_script import send_alert_email

# --- Global Variables for YOLO and Webcam/Video File ---
# Load the YOLOv8 model once when the application starts
# IMPORTANT: Replace the path below with the path to your YOLOv8 model.
yolov8_model = YOLO("D:\\IDEA_CUBE Project\\model\\saved_model.pt")
print("YOLOv8 model loaded successfully.", flush=True)

# Use half precision (FP16) on a CUDA GPU for faster inference; CPU stays FP32.
USE_HALF_PRECISION = torch.cuda.is_available()

# Global variable for video capture object
cap = None
# Flag to control the video stream
is_streaming = False
# Lock for thread-safe access to cap and is_streaming
stream_lock = threading.Lock()

# Flag to indicate if the current video source is a file (True) or webcam (False)
is_video_file_source = False
# Flag to indicate if video processing for a file is done
video_processing_done = False

# Webcam index of the current source, so a reconnect reopens the same camera
_webcam_index = 0
# How many consecutive webcam read failures (each followed by a reopen) before giving up
MAX_WEBCAM_REOPEN_ATTEMPTS = 3

# --- IMPORTANT: Configure Fire Class ID ---
# You need to know the class ID for 'fire' in your specific YOLOv8 model.
# Check the order of classes in your dataset's YAML file or the
# 'Model classes' line printed below.
FIRE_CLASS_ID = 0 # <--- CHANGE THIS to the actual class ID for 'fire' in your model
print(f"Model classes: {yolov8_model.names}", flush=True)
if FIRE_CLASS_ID not in yolov8_model.names:
    print(f"Warning: Class ID {FIRE_CLASS_ID} not found in model names. "
          f"Please verify 'FIRE_CLASS_ID' matches your model's classes.", flush=True)
    print(f"Available class IDs: {list(yolov8_model.names.keys())}", flush=True)

# --- Configuration for Snapshots and JSON Logs ---
SNAPSHOT_DIR = "fire_snapshots"
JSON_LOG_DIRECTORY = "json_logs"
JSON_LOG_FILENAME = "fire_alerts_log.json"
FULL_JSON_LOG_PATH = os.path.join(JSON_LOG_DIRECTORY, JSON_LOG_FILENAME)

# Seconds fire must be continuously detected before an alert is raised
FIRE_ALERT_DURATION_SECONDS = 2.0
# JPEG quality for frames streamed to the browser (built once, reused every frame)
JPEG_ENCODE_PARAMS = [int(cv2.IMWRITE_JPEG_QUALITY), 90]

# Ensure directories exist
os.makedirs(SNAPSHOT_DIR, exist_ok=True)
os.makedirs(JSON_LOG_DIRECTORY, exist_ok=True)

# Variables for tracking fire detection duration (per stream instance)
fire_start_time = None
snapshot_saved_for_current_event = False

# Serialises writes to the JSON log (alerts are handled on background threads)
_json_log_lock = threading.Lock()

# --- JSON Logging Function ---
def log_fire_alert(violation_type, frame_number, image_path, timestamp):
    """Logs fire alert details to a JSON file."""
    log_entry = {
        "violation_type": violation_type,
        "frame_number": frame_number,
        "image_path": image_path,
        "timestamp": timestamp
    }

    with _json_log_lock:
        log_data = []
        if os.path.exists(FULL_JSON_LOG_PATH):
            try:
                with open(FULL_JSON_LOG_PATH, 'r') as f:
                    log_data = json.load(f)
            except json.JSONDecodeError:
                print(f"Warning: Could not decode JSON from {FULL_JSON_LOG_PATH}. Starting with empty log.", flush=True)
                log_data = []

        log_data.append(log_entry)

        try:
            # Write to a temp file and swap it in, so a crash mid-write never corrupts the log
            tmp_path = FULL_JSON_LOG_PATH + ".tmp"
            with open(tmp_path, 'w') as f:
                json.dump(log_data, f, indent=4)
            os.replace(tmp_path, FULL_JSON_LOG_PATH)
            print(f"Logged fire alert details to JSON: {log_entry}", flush=True)
        except Exception as e:
            print(f"Error saving JSON log: {e}", flush=True)

# --- Alert handling (runs off the video loop) ---
def _handle_fire_alert(socketio_instance, frame_number, snapshot_filename, timestamp):
    """Logs the alert and sends the email on a background thread, so the
    multi-second SMTP round trip never freezes the video stream."""
    log_fire_alert("fire", frame_number, snapshot_filename, timestamp)

    # --- Send Email Alert (Real-time) ---
    try:
        send_alert_email(
            violation_type="fire_detection",
            frame_number=frame_number,
            image_path=snapshot_filename,
            timestamp=timestamp
        )
        socketio_instance.emit('email_sent_status', {'message': 'Email sent for fire detection!', 'image_path': snapshot_filename})
    except Exception as e:
        print(f"Error sending email: {e}", flush=True)
        socketio_instance.emit('email_sent_status', {'message': f'Failed to send email: {e}', 'image_path': snapshot_filename, 'error': True})

# --- Video Source Control Functions ---
def start_video_source_capture(source_path):
    """
    Starts the video capture from webcam or a video file.

    Args:
        source_path (int or str): Webcam index (int) or path to video file (str).
    """
    global cap, is_streaming, is_video_file_source, video_processing_done, _webcam_index

    # Accept a webcam index sent as a string, e.g. "0"
    if isinstance(source_path, str) and source_path.strip().isdigit():
        source_path = int(source_path.strip())

    with stream_lock:
        if not is_streaming:
            print(f"Attempting to open video source: {source_path}...", flush=True)
            cap = cv2.VideoCapture(source_path)
            if not cap.isOpened():
                error_msg = f"Failed to open video source: {source_path}. Check path/index and permissions."
                print(error_msg, flush=True)
                return {"status": "error", "message": error_msg}

            if isinstance(source_path, int): # Webcam
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                # Keep only the newest frame so the stream doesn't lag behind when inference is slow
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                _webcam_index = source_path
                is_video_file_source = False
            else: # Video file
                is_video_file_source = True
                video_processing_done = False # Reset for new file processing

            is_streaming = True
            print(f"Video source {source_path} started successfully. Stream flag set to {is_streaming}.", flush=True)
            return {"status": "success", "message": "Video stream started."}
        print("Video stream already running, not restarting.", flush=True)
        return {"status": "info", "message": "Video stream already running."}

def stop_video_source_capture():
    """Stops the video capture."""
    global is_streaming
    with stream_lock:
        if is_streaming:
            is_streaming = False
            # cap.release() is handled by the process_frames_and_emit loop once it exits
            print("Video stream stop signal sent. Stream flag set to False.", flush=True)
            return {"status": "success", "message": "Video stream stopped."}
        print("Video stream not running, nothing to stop.", flush=True)
        return {"status": "info", "message": "Video stream not running."}

# --- Video Processing and Emission Function (for SocketIO) ---
def process_frames_and_emit(socketio_instance: SocketIO):
    """
    Reads frames from video source, processes them with YOLOv8, and emits them
    as JPEG data over a SocketIO connection.
    """
    global cap, is_streaming, fire_start_time, snapshot_saved_for_current_event, video_processing_done

    frame_count = 0
    webcam_reopen_attempts = 0
    # Reset fire detection state for this new streaming session
    fire_start_time = None
    snapshot_saved_for_current_event = False

    print("Starting process_frames_and_emit loop.", flush=True)

    while True:
        with stream_lock:
            # Check if streaming is active AND if cap is valid before trying to read
            if not is_streaming or cap is None or not cap.isOpened():
                print("Exiting process_frames_and_emit loop: streaming stopped, cap is None, or cap is not opened.", flush=True)
                break
            local_cap = cap

        ret, frame = local_cap.read()
        if not ret:
            print("Failed to grab frame from video source (cap.read() returned False).", flush=True)
            if is_video_file_source:
                print("End of video file or error reading file. Stopping file processing.", flush=True)
                video_processing_done = True # Mark video file processing as complete
                with stream_lock:
                    is_streaming = False # For video files, stop streaming automatically at the end
                socketio_instance.emit('video_processing_complete', {'message': 'Video processing finished.'})
                break

            # Webcam: try to reopen the same camera a limited number of times
            webcam_reopen_attempts += 1
            if webcam_reopen_attempts > MAX_WEBCAM_REOPEN_ATTEMPTS:
                print("Stopping stream due to persistent frame read failure.", flush=True)
                break
            print(f"Webcam might have disconnected or is busy. Attempting to re-open "
                  f"({webcam_reopen_attempts}/{MAX_WEBCAM_REOPEN_ATTEMPTS})...", flush=True)
            with stream_lock:
                if not is_streaming:
                    print("Not streaming, so not attempting to re-open webcam. Exiting loop.", flush=True)
                    break
                if cap:
                    cap.release()
                cap = cv2.VideoCapture(_webcam_index)
                if not cap.isOpened():
                    print("Failed to re-open webcam. Stopping stream.", flush=True)
                    is_streaming = False
                    break
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            print("Webcam re-opened successfully. Continuing stream.", flush=True)
            time.sleep(0.5) # Give the camera a moment to start delivering frames
            continue

        webcam_reopen_attempts = 0
        frame_count += 1

        # Perform inference (single frame; verbose=False stops ultralytics printing a line per frame)
        result = yolov8_model.predict(frame, verbose=False, half=USE_HALF_PRECISION)[0]
        annotated_frame = result.plot() # Returns a new image with boxes and labels drawn

        # Check for 'fire' detection directly on the class tensor
        is_fire_detected_in_frame = bool((result.boxes.cls == FIRE_CLASS_ID).any())

        # --- Fire Alert Logic ---
        if is_fire_detected_in_frame:
            now = time.monotonic()
            if fire_start_time is None:
                fire_start_time = now
                snapshot_saved_for_current_event = False
            else:
                current_duration = now - fire_start_time
                if current_duration >= FIRE_ALERT_DURATION_SECONDS and not snapshot_saved_for_current_event:
                    local_time = time.localtime()
                    timestamp_str_filename = time.strftime("%Y%m%d_%H%M%S", local_time)
                    current_timestamp_for_log = time.strftime("%Y-%m-%d %H:%M:%S", local_time)
                    snapshot_filename = os.path.join(SNAPSHOT_DIR, f"fire_alert_{timestamp_str_filename}_frame{frame_count}.jpg")

                    cv2.imwrite(snapshot_filename, annotated_frame)
                    print(f"*** Fire alert: Snapshot saved to {snapshot_filename} (duration: {current_duration:.2f}s) ***", flush=True)
                    snapshot_saved_for_current_event = True

                    # Log + email in the background so the stream keeps flowing
                    threading.Thread(
                        target=_handle_fire_alert,
                        args=(socketio_instance, frame_count, snapshot_filename, current_timestamp_for_log),
                        daemon=True,
                    ).start()
        else:
            fire_start_time = None
            snapshot_saved_for_current_event = False

        # Encode frame as JPEG
        ret, buffer = cv2.imencode('.jpg', annotated_frame, JPEG_ENCODE_PARAMS)
        if not ret:
            print(f"Failed to encode frame {frame_count} to JPEG. Skipping frame.", flush=True)
            continue

        # Base64-encode the JPEG bytes into a data URL the browser can display
        frame_bytes_base64 = base64.b64encode(buffer).decode('ascii')
        socketio_instance.emit('video_frame', {'image': 'data:image/jpeg;base64,' + frame_bytes_base64})

    # Release resources and make sure is_streaming is False when the loop ends
    with stream_lock:
        if cap and cap.isOpened():
            cap.release()
            print("Video source released.", flush=True)
        else:
            print("Video source was already released or not opened.", flush=True)
        is_streaming = False

    print("process_frames_and_emit loop finished.", flush=True)
