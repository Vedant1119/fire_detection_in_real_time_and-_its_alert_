import cv2
from ultralytics import YOLO
import time
import os
import json
import threading
import base64
from flask_socketio import SocketIO # Import SocketIO for type hinting and clarity

# Import the email sending function from your separate script
# IMPORTANT: Ensure 'email_sender_script.py' is in the same directory as this script,
# or in your Python path.
from email_sender_script import send_alert_email

# --- Global Variables for YOLO and Webcam/Video File ---
# Load the YOLOv8 model once when the application starts
# IMPORTANT: Replace 'yolov8n.pt' with the path to your YOLOv8 model.
# If it's not found, ultralytics will attempt to download 'yolov8n.pt'.
yolov8_model = YOLO("D:\\IDEA_CUBE Project\\model\\saved_model.pt")
print("YOLOv8 model loaded successfully.", flush=True)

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

# --- IMPORTANT: Configure Fire Class ID ---
# You need to know the class ID for 'fire' in your specific YOLOv8 model.
# If your model was trained on a custom dataset, check the order of classes
# in your dataset's YAML file or inspect yolov8_model.names after loading.
# For demonstration, let's assume 'fire' is class ID 0.
# Replace this with the correct ID for your model based on your model.names output.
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

# Ensure directories exist
os.makedirs(SNAPSHOT_DIR, exist_ok=True)
os.makedirs(JSON_LOG_DIRECTORY, exist_ok=True)

# Variables for tracking fire detection duration (per stream instance)
fire_start_time = None
snapshot_saved_for_current_event = False

# --- JSON Logging Function ---
def log_fire_alert(violation_type, frame_number, image_path, timestamp):
    """Logs fire alert details to a JSON file."""
    log_data = []
    if os.path.exists(FULL_JSON_LOG_PATH):
        try:
            with open(FULL_JSON_LOG_PATH, 'r') as f:
                log_data = json.load(f)
        except json.JSONDecodeError:
            print(f"Warning: Could not decode JSON from {FULL_JSON_LOG_PATH}. Starting with empty log.", flush=True)
            log_data = []

    log_entry = {
        "violation_type": violation_type,
        "frame_number": frame_number,
        "image_path": image_path,
        "timestamp": timestamp
    }
    log_data.append(log_entry)

    try:
        with open(FULL_JSON_LOG_PATH, 'w') as f:
            json.dump(log_data, f, indent=4)
        print(f"Logged fire alert details to JSON: {log_entry}", flush=True)
    except Exception as e:
        print(f"Error saving JSON log: {e}", flush=True)

# --- Video Source Control Functions ---
def start_video_source_capture(source_path):
    """
    Starts the video capture from webcam or a video file.

    Args:
        source_path (int or str): Webcam index (int) or path to video file (str).
    """
    global cap, is_streaming, is_video_file_source, video_processing_done
    with stream_lock:
        if not is_streaming:
            print(f"Attempting to open video source: {source_path}...", flush=True)
            cap = cv2.VideoCapture(source_path)
            if not cap.isOpened():
                error_msg = f"Failed to open video source: {source_path}. Check path/index and permissions."
                print(error_msg, flush=True)
                return {"status": "error", "message": error_msg}
            
            # Set a reasonable resolution for the webcam if possible
            if isinstance(source_path, int): # Only set for webcams
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                is_video_file_source = False
            else: # It's a video file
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
            # cap.release() will be handled by the process_frames_and_emit loop once it exits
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
    # Reset fire detection state for this new streaming session
    fire_start_time = None
    snapshot_saved_for_current_event = False
    
    print("Starting process_frames_and_emit loop.", flush=True)

    while True:
        with stream_lock:
            # Check if streaming is active AND if cap is valid before trying to read
            if not is_streaming or cap is None or not cap.isOpened():
                print("Exiting process_frames_and_emit loop: streaming stopped, cap is None, or cap is not opened.", flush=True)
                break # Exit if streaming is stopped or camera not open/valid

        ret, frame = cap.read()
        if not ret:
            print("Failed to grab frame from video source (cap.read() returned False).", flush=True)
            if is_video_file_source:
                print("End of video file or error reading file. Stopping file processing.", flush=True)
                video_processing_done = True # Mark video file processing as complete
                # For video files, we stop streaming automatically at the end
                with stream_lock:
                    is_streaming = False # Signal to stop the loop
                socketio_instance.emit('video_processing_complete', {'message': 'Video processing finished.'})
                break # Exit loop for video file
            else: # Webcam
                print("Webcam might have disconnected or is busy. Attempting to re-open...", flush=True)
                with stream_lock:
                    if is_streaming: # Only try to re-open if we're still supposed to be streaming
                        if cap: # Ensure cap exists before releasing
                            cap.release() 
                        cap = cv2.VideoCapture(0) # Try default webcam index again
                        if not cap.isOpened():
                            print("Failed to re-open webcam. Stopping stream.", flush=True)
                            is_streaming = False # Stop streaming if re-open fails
                            break
                        else:
                            print("Webcam re-opened successfully. Continuing stream.", flush=True)
                            continue # Skip to next iteration to read new frame
                    else:
                        print("Not streaming, so not attempting to re-open webcam. Exiting loop.", flush=True)
                        break
            print("Stopping stream due to persistent frame read failure.", flush=True)
            break # Break if re-opening also fails or not streaming

        frame_count += 1
        is_fire_detected_in_frame = False

        # Perform inference
        results = yolov8_model(frame, stream=True)

        annotated_frame = frame.copy()
        for r in results:
            annotated_frame = r.plot() # Draws boxes, labels, etc.

            # Check for 'fire' detection
            if FIRE_CLASS_ID in r.boxes.cls.int().tolist():
                is_fire_detected_in_frame = True

        # --- Fire Alert Logic ---
        if is_fire_detected_in_frame:
            if fire_start_time is None:
                fire_start_time = time.time()
                snapshot_saved_for_current_event = False
            else:
                current_duration = time.time() - fire_start_time
                if current_duration >= 2.0 and not snapshot_saved_for_current_event:
                    timestamp_str_filename = time.strftime("%Y%m%d_%H%M%S")
                    snapshot_filename = os.path.join(SNAPSHOT_DIR, f"fire_alert_{timestamp_str_filename}_frame{frame_count}.jpg")
                    cv2.imwrite(snapshot_filename, annotated_frame)
                    print(f"*** Fire alert: Snapshot saved to {snapshot_filename} (duration: {current_duration:.2f}s) ***", flush=True)
                    snapshot_saved_for_current_event = True

                    current_timestamp_for_log = time.strftime("%Y-%m-%d %H:%M:%S")
                    log_fire_alert("fire", frame_count, snapshot_filename, current_timestamp_for_log)

                    # --- Send Email Alert (Real-time) ---
                    try:
                        send_alert_email(
                            violation_type="fire_detection",
                            frame_number=frame_count,
                            image_path=snapshot_filename,
                            timestamp=current_timestamp_for_log
                        )
                        socketio_instance.emit('email_sent_status', {'message': 'Email sent for fire detection!', 'image_path': snapshot_filename})
                    except Exception as e:
                        print(f"Error sending email: {e}", flush=True)
                        socketio_instance.emit('email_sent_status', {'message': f'Failed to send email: {e}', 'image_path': snapshot_filename, 'error': True})
        else:
            fire_start_time = None
            snapshot_saved_for_current_event = False

        # Encode frame as JPEG with specific quality
        encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), 90] 
        ret, buffer = cv2.imencode('.jpg', annotated_frame, encode_param)
        if not ret:
            print(f"Failed to encode frame {frame_count} to JPEG. Skipping frame.", flush=True)
            continue # Skip this frame if encoding fails
            
        # Convert buffer to bytes, then base64 encode, then decode to string for JSON
        frame_bytes_base64 = base64.b64encode(buffer.tobytes()).decode('utf-8')

        # Emit the frame over SocketIO
        socketio_instance.emit('video_frame', {'image': 'data:image/jpeg;base64,' + frame_bytes_base64})
        
        # Add a small delay to control frame rate, if needed for stability
        # time.sleep(0.01) # ~100 FPS, adjust as needed for performance vs. smoothness

    # Release resources when stream ends
    with stream_lock:
        if cap and cap.isOpened(): # Ensure cap exists and is opened before releasing
            cap.release()
            print("Video source released.", flush=True)
        else:
            print("Video source was already released or not opened.", flush=True)
    
    # Ensure is_streaming is False when the loop finishes naturally (e.g., end of video file)
    with stream_lock:
        is_streaming = False
    
    print("process_frames_and_emit loop finished.", flush=True)

