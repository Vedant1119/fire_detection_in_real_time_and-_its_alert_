from flask import Flask, render_template, request, jsonify, redirect, url_for
from flask_socketio import SocketIO, emit
import threading
import time
import os
from werkzeug.utils import secure_filename

# Import functions from the core detection logic file
from yolov8_video_detection import start_video_source_capture, stop_video_source_capture, process_frames_and_emit, is_video_file_source, video_processing_done

# --- Flask App Initialization ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_strong_random_secret_key_here' # IMPORTANT: Change this to a strong, random key!
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading') # Use threading for async

# --- Upload Folder Configuration ---
UPLOAD_FOLDER = 'uploaded_videos'
ALLOWED_EXTENSIONS = {'mp4', 'avi', 'mov', 'mkv'} # Define allowed video extensions
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True) # Ensure upload directory exists

# Global thread for video processing
video_thread = None

# --- Helper function for allowed file types ---
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- SocketIO Events ---
@socketio.on('connect')
def handle_connect():
    print('Client connected:', request.sid)
    # When a client connects to the upload page, inform them if a video is already processed
    if is_video_file_source and video_processing_done:
        emit('video_processing_complete', {'message': 'Video processing finished.'})

@socketio.on('disconnect')
def handle_disconnect():
    print('Client disconnected:', request.sid)
    # When a client disconnects, stop the webcam if no other clients are streaming
    # For simplicity, we stop if any client disconnects. For multi-client, more complex logic is needed.
    global video_thread
    if video_thread and video_thread.is_alive():
        print("Stopping video stream due to client disconnect.")
        stop_video_source_capture() # Signal the video thread to stop

# --- Flask Routes ---
@app.route('/')
def index():
    """Renders the main webcam detection page."""
    return render_template('index.html')

@app.route('/upload')
def upload_page():
    """Renders the video upload page."""
    return render_template('upload.html')

@app.route('/start_stream', methods=['POST'])
def start_stream():
    """Endpoint to start the video stream (webcam or uploaded file)."""
    global video_thread
    source_type = request.json.get('source_type')
    source_path = request.json.get('source_path') # This will be webcam_index (int) or file_path (str)

    # Signal the core logic to start video capture
    result = start_video_source_capture(source_path)
    
    if result['status'] == 'success':
        # Start a new thread to process frames and emit them via SocketIO
        if video_thread is None or not video_thread.is_alive():
            video_thread = threading.Thread(target=process_frames_and_emit, args=(socketio,))
            video_thread.daemon = True # Allow the thread to exit when the main program exits
            video_thread.start()
            print("Video processing thread started.")
        return jsonify({"status": "success", "message": "Video stream started."})
    
    return jsonify(result) # Return error/info from start_video_source_capture

@app.route('/stop_stream', methods=['POST'])
def stop_stream():
    """Endpoint to stop the video stream."""
    result = stop_video_source_capture() # Signal the core logic to stop video capture
    
    # Wait for the video thread to finish, if it's running
    global video_thread
    if video_thread and video_thread.is_alive():
        video_thread.join(timeout=5) # Give it a few seconds to clean up
        if video_thread.is_alive():
            print("Warning: Video thread did not terminate gracefully.")
        video_thread = None # Clear the thread reference
        
    return jsonify(result)

@app.route('/upload_video', methods=['POST'])
def upload_video():
    """Handles video file uploads and starts processing."""
    if 'video_file' not in request.files:
        return jsonify({"status": "error", "message": "No video file part"}), 400
    
    file = request.files['video_file']
    
    if file.filename == '':
        return jsonify({"status": "error", "message": "No selected file"}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        try:
            file.save(filepath)
            print(f"File uploaded successfully to: {filepath}", flush=True)
            
            # Start processing the uploaded video file
            # This will set is_video_file_source to True in yolov8_video_detection.py
            result = start_video_source_capture(filepath)
            
            if result['status'] == 'success':
                global video_thread
                if video_thread is None or not video_thread.is_alive():
                    video_thread = threading.Thread(target=process_frames_and_emit, args=(socketio,))
                    video_thread.daemon = True
                    video_thread.start()
                    print("Video processing thread started for uploaded file.")
                return jsonify({"status": "success", "message": "Video uploaded and processing started.", "filepath": filepath})
            else:
                return jsonify(result), 500 # Return error from capture start
        except Exception as e:
            print(f"Error saving or processing uploaded file: {e}", flush=True)
            return jsonify({"status": "error", "message": f"Error saving or processing file: {e}"}), 500
    else:
        return jsonify({"status": "error", "message": "Invalid file type. Allowed: mp4, avi, mov, mkv"}), 400

# --- Run the Flask App ---
if __name__ == '__main__':
    # Use socketio.run() instead of app.run() when using Flask-SocketIO
    # debug=True should be used carefully in production
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)

