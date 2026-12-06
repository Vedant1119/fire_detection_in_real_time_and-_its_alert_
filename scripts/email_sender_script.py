# import smtplib
# import os
# from email.mime.multipart import MIMEMultipart
# from email.mime.text import MIMEText
# from email.mime.base import MIMEBase
# from email import encoders
# import time # For generating a timestamp in the example usage

# # --- Email Configuration ---
# # IMPORTANT: For security, it's highly recommended to use an "App Password"
# # for your Gmail account instead of your regular password if you have 2-Factor Authentication enabled.
# # You can generate an App Password in your Google Account security settings.
# SMTP_SERVER = "smtp.gmail.com"
# SMTP_PORT = 587
# SENDER_EMAIL = "vedantmadankar111@gmail.com" # <--- Your Sender Email
# SENDER_PASSWORD = "gxji lrnd jqsx nsxu"     # <--- Your App Password or Regular Password
# RECEIVER_EMAIL = "vedantmadankar121@gmail.com" # <--- Receiver Email

# def send_alert_email(violation_type, frame_number, image_path, timestamp):
#     """
#     Sends an email alert with details of the detected violation and an attached snapshot.

#     Args:
#         violation_type (str): The type of violation detected (e.g., "fire_detection").
#         frame_number (int): The frame number where the violation occurred.
#         image_path (str): The file path to the saved snapshot image.
#         timestamp (str): The timestamp of the detection.
#     """
#     # Create the email message
#     msg = MIMEMultipart()
#     msg["From"] = SENDER_EMAIL
#     msg["To"] = RECEIVER_EMAIL
#     msg["Subject"] = f"ALERT: {violation_type.replace('_', ' ').title()} Detected!"

#     # Email body
#     body = f"""
#     Violation Alert 🚨

#     Violation Type: {violation_type.replace('_', ' ').title()}
#     Frame Number: {frame_number}
#     Timestamp: {timestamp}

#     Please find the attached snapshot of the event.
#     """
#     msg.attach(MIMEText(body, "plain"))

#     # Attach the violation image
#     if os.path.exists(image_path):
#         try:
#             with open(image_path, "rb") as image_file:
#                 img_attachment = MIMEBase("application", "octet-stream")
#                 img_attachment.set_payload(image_file.read())
#                 encoders.encode_base64(img_attachment)
#                 img_attachment.add_header("Content-Disposition", f"attachment; filename={os.path.basename(image_path)}")
#                 msg.attach(img_attachment)
#             print(f"[INFO] Attached image: {os.path.basename(image_path)}")
#         except Exception as e:
#             print(f"[WARNING] Could not attach image {image_path}: {e}")
#     else:
#         print(f"[WARNING] Image not found at {image_path}. Email will be sent without attachment.")

#     try:
#         # Connect to the SMTP server and send the email
#         server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
#         server.starttls()  # Secure the connection
#         server.login(SENDER_EMAIL, SENDER_PASSWORD)
#         server.send_message(msg)
#         print("[INFO] Email alert sent successfully!")
#     except smtplib.SMTPAuthenticationError:
#         print("[ERROR] Failed to send email: Authentication Error. "
#               "Please check your email address and password/app password.")
#     except smtplib.SMTPConnectError:
#         print("[ERROR] Failed to send email: Could not connect to SMTP server. "
#               "Check server address, port, and internet connection.")
#     except Exception as e:
#         print(f"[ERROR] Failed to send email: {e}")
#     finally:
#         if 'server' in locals() and server: # Ensure server object exists and is not None before quitting
#             server.quit()

# # --- Example Usage for the Email Sender Script ---
# if __name__ == "__main__":
#     print("This script is designed to send email alerts.")
#     print("To test, ensure you have a sample image file.")

#     # Example values (replace with actual data from your detection script)
#     sample_violation_type = "fire_detection"
#     sample_frame_number = 1234
#     sample_image_path = "fire_snapshots/fire_alert_20250717_123456_frame1234.jpg" # <--- Create a dummy file for testing
#     sample_timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

#     print(f"\nAttempting to send a test email for {sample_violation_type}...")
#     # You would call this function from your detection script
#     # after a snapshot is saved.
#     send_alert_email(
#         violation_type=sample_violation_type,
#         frame_number=sample_frame_number,
#         image_path=sample_image_path,
#         timestamp=sample_timestamp
#     )
#     print("\nTest email attempt finished.")
import smtplib
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
import time # For generating a timestamp in the example usage

# --- Email Configuration ---
# IMPORTANT: For security, it's highly recommended to use an "App Password"
# for your Gmail account instead of your regular password if you have 2-Factor Authentication enabled.
# You can generate an App Password in your Google Account security settings.
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
SENDER_EMAIL = "vedantmadankar111@gmail.com" # <--- Your Sender Email
SENDER_PASSWORD = "gxji lrnd jqsx nsxu"     # <--- Your App Password or Regular Password
RECEIVER_EMAIL = "vedantmadankar121@gmail.com" # <--- Receiver Email

def send_alert_email(violation_type, frame_number, image_path, timestamp):
    """
    Sends an email alert with details of the detected violation and an attached snapshot.

    Args:
        violation_type (str): The type of violation detected (e.g., "fire_detection").
        frame_number (int): The frame number where the violation occurred.
        image_path (str): The file path to the saved snapshot image.
        timestamp (str): The timestamp of the detection.
    """
    # Create the email message
    msg = MIMEMultipart()
    msg["From"] = SENDER_EMAIL
    msg["To"] = RECEIVER_EMAIL
    msg["Subject"] = f"ALERT: {violation_type.replace('_', ' ').title()} Detected!"

    # Email body
    body = f"""
    Violation Alert 🚨

    Violation Type: {violation_type.replace('_', ' ').title()}
    Frame Number: {frame_number}
    Timestamp: {timestamp}

    Please find the attached snapshot of the event.
    """
    msg.attach(MIMEText(body, "plain"))

    # Attach the violation image
    if os.path.exists(image_path):
        try:
            with open(image_path, "rb") as image_file:
                img_attachment = MIMEBase("application", "octet-stream")
                img_attachment.set_payload(image_file.read())
                encoders.encode_base64(img_attachment)
                img_attachment.add_header("Content-Disposition", f"attachment; filename={os.path.basename(image_path)}")
                msg.attach(img_attachment)
            print(f"[INFO] Attached image: {os.path.basename(image_path)}")
        except Exception as e:
            print(f"[WARNING] Could not attach image {image_path}: {e}")
    else:
        print(f"[WARNING] Image not found at {image_path}. Email will be sent without attachment.")

    try:
        # Connect to the SMTP server and send the email
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()  # Secure the connection
        server.login(SENDER_EMAIL, SENDER_PASSWORD)
        server.send_message(msg)
        print("[INFO] Email alert sent successfully!")
    except smtplib.SMTPAuthenticationError:
        print("[ERROR] Failed to send email: Authentication Error. "
              "Please check your email address and password/app password.")
    except smtplib.SMTPConnectError:
        print("[ERROR] Failed to send email: Could not connect to SMTP server. "
              "Check server address, port, and internet connection.")
    except Exception as e:
        print(f"[ERROR] Failed to send email: {e}")
    finally:
        if 'server' in locals() and server: # Ensure server object exists and is not None before quitting
            server.quit()

# --- Example Usage for the Email Sender Script ---
if __name__ == "__main__":
    print("This script is designed to send email alerts.")
    print("To test, ensure you have a sample image file.")

    # Example values (replace with actual data from your detection script)
    sample_violation_type = "fire_detection"
    sample_frame_number = 1234
    sample_image_path = "fire_snapshots/fire_alert_20250717_123456_frame1234.jpg" # <--- Create a dummy file for testing
    sample_timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

    print(f"\nAttempting to send a test email for {sample_violation_type}...")
    # You would call this function from your detection script
    # after a snapshot is saved.
    send_alert_email(
        violation_type=sample_violation_type,
        frame_number=sample_frame_number,
        image_path=sample_image_path,
        timestamp=sample_timestamp
    )
    print("\nTest email attempt finished.")
