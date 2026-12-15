import os
import socket
import subprocess
import sys
import threading
import time

import cv2
import numpy as np

from protocol import send_packet, recv_packet

# Server address we want to connect to (must match the server)
HOST = "localhost"
PORT = 12345


def open_image_file(path):
    """Open an image file with the default program on the computer.
    This is just for convenience so the user sees the received photo."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # Windows
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])  # macOS
        else:
            subprocess.Popen(["xdg-open", path])  # Linux
    except Exception as e:
        print(f"Could not open image automatically: {e}")


def capture_and_send_photo(client_socket, nickname):
    """Take one photo from the webcam and send it to the server.
    Steps: open camera -> read frame -> encode to JPG -> send as bytes."""
    print("Opening camera...")

    # Try a few camera options (different index/backend) because Linux camera setups vary
    cap = None
    for index in (0, 1, 2):
        # Try normal open first
        temp = cv2.VideoCapture(index)
        if temp.isOpened():
            cap = temp
            break
        temp.release()

        # Try V4L2 backend (common on Linux)
        temp = cv2.VideoCapture(index, cv2.CAP_V4L2)
        if temp.isOpened():
            cap = temp
            break
        temp.release()

    frame = None

    if cap is not None and cap.isOpened():
        # Read a few frames first to let the camera adjust (brightness/focus)
        for _ in range(5):
            cap.read()

        ret, frame = cap.read()  # ret = True/False, frame = the image
        cap.release()            # always release the camera when done

        if not ret or frame is None:
            print("Error: Failed to capture image from camera.")
            frame = None
    else:
        print("Error: Could not access the camera.")
        print("Tip: check camera with: ls /dev/video*  (and close other apps using it)")

    # Fallback for exam/demo when no camera is available: send an image file instead
    if frame is None:
        path = input("No camera. Enter image path to send (or press Enter to cancel): ").strip()
        if not path:
            return
        frame = cv2.imread(path)  # reads image from disk
        if frame is None:
            print("Error: Could not read that image file.")
            return

    # Convert the image (frame) into JPG bytes
    success, encoded = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    if not success:
        print("Error: Failed to encode image.")
        return

    # Build the message: "IMG|nickname|" + jpg bytes
    # We include the nickname so others know who sent the photo
    header = f"IMG|{nickname}|".encode("utf-8")
    payload = header + encoded.tobytes()

    try:
        send_packet(client_socket, payload)
        print("Photo sent!")
    except OSError:
        print("Could not send photo. Connection is closed.")


def receive_messages(client_socket):
    """Receive messages from the server in a loop.
    This runs in a SEPARATE THREAD so we can receive messages while typing."""
    while True:
        try:
            packet = recv_packet(client_socket)
            if not packet:
                print("Server closed the connection.")
                break

            # If it's a text message: b"TEXT|Hello"
            if packet.startswith(b"TEXT|"):
                text = packet[5:].decode("utf-8")  # remove "TEXT|"
                print(text)

            # If it's an image: b"IMG|sender|<jpg bytes>"
            elif packet.startswith(b"IMG|"):
                # Split into 3 parts max: ["IMG", "sender", "<jpg bytes>"]
                parts = packet.split(b"|", 2)
                if len(parts) != 3:
                    continue

                sender = parts[1].decode("utf-8", errors="replace")
                img_bytes = parts[2]

                # Convert raw bytes back into an OpenCV image
                img_array = np.frombuffer(img_bytes, dtype=np.uint8)
                frame = cv2.imdecode(img_array, cv2.IMREAD_COLOR)

                if frame is None:
                    print(f"[Photo from {sender}] Could not decode image.")
                    continue

                # Save the image to a folder
                os.makedirs("received_photos", exist_ok=True)
                filename = f"received_photos/{sender}_{int(time.time())}.jpg"
                cv2.imwrite(filename, frame)

                print(f"[Photo from {sender}] Saved to {filename}")
                open_image_file(filename)

        except OSError:
            # Socket was closed
            break


def send_messages(client_socket, nickname):
    """Read user input and send it to the server.
    This runs in the MAIN THREAD."""
    print("Type a message, '/pic' to send a photo, or 'exit' to quit.")

    while True:
        try:
            message = input()
        except (EOFError, KeyboardInterrupt):
            # Happens on Ctrl+C or end of input
            message = "exit"

        # Exit command
        if message.lower() == "exit":
            print("Closing connection...")
            try:
                client_socket.close()
            except Exception:
                pass
            break

        # Ignore empty messages
        if not message.strip():
            continue

        # Photo command
        if message.strip().lower() == "/pic":
            capture_and_send_photo(client_socket, nickname)
            continue

        # Normal text message: send as "TEXT|..."
        try:
            send_packet(client_socket, f"TEXT|{message}".encode("utf-8"))
        except OSError:
            print("Could not send message. Connection is closed.")
            break


def start_client():
    """Connect to the server, send nickname, then start sending/receiving."""
    # Create a TCP socket and connect to the server
    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    client_socket.connect((HOST, PORT))

    # Ask the user for a nickname (must not be empty)
    nickname = ""
    while not nickname:
        nickname = input("Enter your nickname: ").strip()
        if not nickname:
            print("Nickname cannot be empty.")

        #yapidor

    # Send nickname as the first packet
    send_packet(client_socket, nickname.encode("utf-8"))

    # Start a thread that listens for incoming messages from the server
    # daemon=True means it will stop automatically when the main program exits
    receive_thread = threading.Thread(target=receive_messages, args=(client_socket,), daemon=True)
    receive_thread.start()

    # Main thread handles user input and sending
    send_messages(client_socket, nickname)


# Run the client only when executing this file directly
if __name__ == "__main__":
    start_client()
