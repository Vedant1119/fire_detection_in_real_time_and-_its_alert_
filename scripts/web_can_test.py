import cv2
from ultralytics import YOLO
import time
import os # For creating directories and path manipulation
import json # For handling JSON log file

# Import the email sending function from your separate script
# IMPORTANT: Ensure 'email_sender_script.py' is in the same directory as this script,
# or in your Python path.
from email_sender_script import send_alert_email

def detect_objects_in_video(video_source, model_path, output_path="output_video.mp4",
                            snapshot_dir="fire_snapshots", json_log_directory="json_logs", json_log_filename="fire_alerts_log.json"):
    """
    Performs object detection using a YOLOv8 model on a video file or webcam stream.
    Saves snapshots when a 'fire' alert is detected for more than 2 seconds,
    logs details to a JSON file, and sends an email alert in real-time.

    Args:
        video_source (str or int): The path to the input video file (str)
                                   or the webcam index (int, e.g., 0 for default webcam).
        model_path (str): The path to the trained YOLOv8 model (e.g., 'yolov8n.pt').
        output_path (str, optional): The path to save the output video with detections.
                                     Defaults to "output_video.mp4".
        snapshot_dir (str, optional): Directory to save fire alert snapshots.
                                      Defaults to "fire_snapshots".
        json_log_directory (str, optional): The directory where the JSON log file will be stored.
                                            Defaults to "json_logs".
        json_log_filename (str, optional): The name of the JSON log file.
                                           Defaults to "fire_alerts_log.json".
    """
    try:
        # Load the YOLOv8 model
        model = YOLO(model_path)
        print(f"YOLOv8 model loaded successfully from: {model_path}")

        # --- IMPORTANT: Configure Fire Class ID ---
        # You need to know the class ID for 'fire' in your specific YOLOv8 model.
        # If your model was trained on a custom dataset, check the order of classes
        # in your dataset's YAML file or inspect model.names after loading.
        # For demonstration, let's assume 'fire' is class ID 0.
        # Replace this with the correct ID for your model based on your model.names output.
        fire_class_id = 0 # <--- CHANGE THIS to the actual class ID for 'fire' in your model
        # You can inspect model.names to see the mapping:
        print(f"Model classes: {model.names}")
        if fire_class_id not in model.names:
            print(f"Warning: Class ID {fire_class_id} not found in model names. "
                  f"Please verify 'fire_class_id' matches your model's classes.")
            print(f"Available class IDs: {list(model.names.keys())}")


        # Create snapshot directory if it doesn't exist
        if not os.path.exists(snapshot_dir):
            os.makedirs(snapshot_dir)
            print(f"Created snapshot directory: {snapshot_dir}")

        # Construct the full path for the JSON log file
        full_json_log_path = os.path.join(json_log_directory, json_log_filename)

        # Create JSON log directory if it doesn't exist
        if not os.path.exists(json_log_directory):
            os.makedirs(json_log_directory)
            print(f"Created JSON log directory: {json_log_directory}")

        # Initialize or load the JSON log file
        log_data = []
        if os.path.exists(full_json_log_path):
            try:
                with open(full_json_log_path, 'r') as f:
                    log_data = json.load(f)
                print(f"Loaded existing log data from: {full_json_log_path}")
            except json.JSONDecodeError:
                print(f"Warning: Could not decode JSON from {full_json_log_path}. Starting with empty log.")
                log_data = []
        else:
            print(f"JSON log file not found at {full_json_log_path}. A new one will be created.")


        # Open the video source (webcam or video file)
        cap = cv2.VideoCapture(video_source)
        if not cap.isOpened():
            if isinstance(video_source, int):
                print(f"Error: Could not open webcam with index {video_source}. "
                      "Please check if the webcam is connected and not in use.")
            else:
                print(f"Error: Could not open video file at {video_source}")
            return

        # Get video properties for output video writer
        # For webcam, frame_width and frame_height might be 0 initially,
        # so we'll get them after the first frame read.
        frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = int(cap.get(cv2.CAP_PROP_FPS))
        
        # If FPS is 0 (common for some webcams), set a default
        if fps == 0:
            fps = 30 # Default to 30 FPS for webcam recording

        fourcc = cv2.VideoWriter_fourcc(*'mp4v') # Codec for .mp4 files

        # Initialize video writer to save the output video
        # This will create an output video even for webcam streams
        out = cv2.VideoWriter(output_path, fourcc, fps, (frame_width, frame_height))
        print(f"Output video will be saved to: {output_path}")

        # Variables for tracking fire detection duration
        fire_start_time = None
        is_fire_detected_in_frame = False
        snapshot_saved_for_current_event = False

        frame_count = 0
        while True:
            ret, frame = cap.read()
            if not ret:
                print("Failed to grab frame. Exiting...")
                break # Break the loop if no more frames are available or webcam disconnects

            frame_count += 1
            is_fire_detected_in_frame = False # Reset for current frame

            # Perform inference on the current frame
            # 'stream=True' is recommended for video processing for efficiency
            results = model(frame, stream=True)

            annotated_frame = frame.copy() # Start with a copy of the original frame
            for r in results:
                # 'plot()' method draws bounding boxes, labels, and confidence scores directly on the frame
                # Make sure to assign the result of plot() back to annotated_frame
                annotated_frame = r.plot()

                # Check for 'fire' detection in the current frame
                # r.boxes.cls contains the class IDs of detected objects
                if fire_class_id is not None and fire_class_id in r.boxes.cls.int().tolist():
                    is_fire_detected_in_frame = True

            # --- Fire Alert Logic ---
            if is_fire_detected_in_frame:
                if fire_start_time is None: # First detection of fire in a sequence
                    fire_start_time = time.time()
                    snapshot_saved_for_current_event = False # Reset for new sequence
                    print(f"Fire detected. Starting timer at {fire_start_time:.2f}s.")
                else:
                    current_duration = time.time() - fire_start_time
                    if current_duration >= 2.0 and not snapshot_saved_for_current_event:
                        # Fire detected for more than 2 seconds, save snapshot
                        timestamp_str_filename = time.strftime("%Y%m%d_%H%M%S")
                        snapshot_filename = os.path.join(snapshot_dir, f"fire_alert_{timestamp_str_filename}_frame{frame_count}.jpg")
                        cv2.imwrite(snapshot_filename, annotated_frame)
                        print(f"*** Fire alert: Snapshot saved to {snapshot_filename} (duration: {current_duration:.2f}s) ***")
                        snapshot_saved_for_current_event = True # Mark that snapshot has been saved for this event

                        # --- Log details to JSON file ---
                        current_timestamp_for_log = time.strftime("%Y-%m-%d %H:%M:%S")
                        log_entry = {
                            "violation_type": "fire",
                            "frame_number": frame_count,
                            "image_path": snapshot_filename,
                            "timestamp": current_timestamp_for_log
                        }
                        log_data.append(log_entry)
                        print(f"Logged fire alert details to JSON: {log_entry}")

                        # --- Send Email Alert in Real-time ---
                        print(f"Triggering email for fire detection at frame {frame_count}, "
                              f"snapshot: {snapshot_filename}, timestamp: {current_timestamp_for_log}")
                        send_alert_email(
                            violation_type="fire_detection",
                            frame_number=frame_count,
                            image_path=snapshot_filename,
                            timestamp=current_timestamp_for_log
                        )
            else:
                # Fire is no longer detected, reset timer and flags
                fire_start_time = None
                snapshot_saved_for_current_event = False


            # Display the annotated frame (optional: for real-time viewing)
            cv2.imshow("YOLOv8 Object Detection", annotated_frame)

            # Write the annotated frame to the output video file
            out.write(annotated_frame)

            # Break the loop if 'q' is pressed
            if cv2.waitKey(1) & 0xFF == ord('q'):
                print("Exiting video processing.")
                break

        print("\nVideo processing complete.")

    except Exception as e:
        print(f"An error occurred: {e}")
    finally:
        # Release video capture and writer objects
        if 'cap' in locals() and cap.isOpened():
            cap.release()
            print("Video capture released.")
        if 'out' in locals() and out.isOpened():
            out.release()
            print("Video writer released.")
        cv2.destroyAllWindows() # Close all OpenCV windows
        print("OpenCV windows closed.")

        # Save the updated log data to the JSON file
        if 'log_data' in locals():
            print(f"Attempting to save JSON log. Current log_data has {len(log_data)} entries.")
            try:
                with open(full_json_log_path, 'w') as f:
                    json.dump(log_data, f, indent=4)
                print(f"JSON log saved successfully to: {full_json_log_path}")
            except Exception as e:
                print(f"Error saving JSON log: {e}")


# --- Example Usage ---
if __name__ == "__main__":
    # IMPORTANT:
    # Set video_source to 0 for webcam, or a string path for a video file.
    # If you have multiple webcams, try 1, 2, etc.
    video_input_source = 0 # <--- CHANGE THIS to 0 for webcam, or "path/to/your/video.mp4" for a file

    # 2. Replace 'yolov8n.pt' with the path to your YOLOv8 model.
    #    If you don't have one, 'ultralytics' will automatically download 'yolov8n.pt'
    #    the first time you use it if it's not found locally.
    #    Other common models include 'yolov8s.pt', 'yolov8m.pt', 'yolov8l.pt', 'yolov8x.pt'.
    yolov8_model_path = "D:\\IDEA_CUBE Project\\model\\saved_model.pt"# <--- CHANGE THIS if you have a different model or path
    output_video_path = "D:\\IDEA_CUBE Project\\output_dir\\output.mp4" # <--- Optional: change output name
    snapshot_output_directory = "D:\\IDEA_CUBE Project\\Snapshots" # <--- Optional: change snapshot directory name
    
    # --- IMPORTANT: Specify the directory and filename for the JSON log ---
    # Ensure this directory exists and your script has write permissions to it.
    json_log_directory_path = "D:\\IDEA_CUBE Project\\json_logs" # <--- CHANGE THIS to your desired directory
    json_log_file_name = "fire_alerts_log.json"                  # <--- This is the actual file name

    print(f"Attempting to detect objects using source: {video_input_source}")
    print(f"Using YOLOv8 model: {yolov8_model_path}")

    # Call the detection function
    detect_objects_in_video(
        video_input_source, # Pass the video source (webcam index or file path)
        yolov8_model_path,
        output_video_path,
        snapshot_output_directory,
        json_log_directory_path,
        json_log_file_name
    )

    print(f"\nDetection process finished. Check '{output_video_path}' for the output video.")
    print(f"Fire alert snapshots (if any) will be saved in the '{snapshot_output_directory}' directory.")
    print(f"Fire alert details will be logged in '{os.path.join(json_log_directory_path, json_log_file_name)}'.")
    print("If the video window appeared, press 'q' to close it after viewing.")
