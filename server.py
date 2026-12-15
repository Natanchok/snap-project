import socket
import threading

from protocol import send_packet, recv_packet

# Server settings
HOST = "localhost"  # where the server runs (localhost = this computer only)
PORT = 12345        # port number the server listens on

# Shared data (used by multiple threads at the same time)
clients = []            # list of connected client sockets
nicknames = {}          # maps client socket -> nickname
lock = threading.Lock()  # lock prevents two threads from changing the lists at once


def remove_client(client_socket):
    """Remove a client from the server lists.
    We use a lock because several threads may call this at the same time."""
    with lock:  # only one thread can enter this block at a time
        if client_socket in clients:
            clients.remove(client_socket)
        # pop removes the key if it exists; None means "do nothing if missing"
        nicknames.pop(client_socket, None)


def broadcast(data, sender_socket):
    """Send data to all clients EXCEPT the sender.
    data is bytes (already in packet format for our app: TEXT|... or IMG|...)."""
    # Make a copy of the list so we can loop safely even if clients changes
    with lock:
        recipients = list(clients)

    for client in recipients:
        if client == sender_socket:
            continue  # don't send the message back to the person who sent it
        try:
            send_packet(client, data)
        except Exception:
            # If sending fails, the client is probably disconnected
            remove_client(client)


def handle_client(client_socket):
    """This function runs in its own thread for EACH connected client.
    It receives messages from that client and forwards them to others."""
    nickname = None

    # 1) First packet from the client should be their nickname
    try:
        raw_nick = recv_packet(client_socket)
        if raw_nick:
            nickname = raw_nick.decode("utf-8").strip()
    except Exception:
        nickname = None

    # If no nickname was received, close the connection
    if not nickname:
        client_socket.close()
        print("Client disconnected before sending a nickname.")
        return

    # 2) Check nickname is not already used, then save the client
    with lock:
        if nickname in nicknames.values():
            try:
                send_packet(client_socket, b"TEXT|Nickname already taken.")
            except Exception:
                pass
            client_socket.close()
            print(f"Rejected '{nickname}' (nickname already taken).")
            return

        clients.append(client_socket)
        nicknames[client_socket] = nickname

    # 3) Welcome the new client and tell everyone they joined
    print(f"{nickname} connected.")
    try:
        send_packet(client_socket, f"TEXT|Welcome {nickname}!".encode("utf-8"))
    except Exception:
        remove_client(client_socket)
        client_socket.close()
        return

    broadcast(f"TEXT|{nickname} joined the chat.".encode("utf-8"), client_socket)

    # 4) Main loop: keep receiving packets from this client
    while True:
        try:
            packet = recv_packet(client_socket)
            if not packet:
                # None means the client disconnected
                print(f"{nickname} disconnected.")
                break

            # Text message format: b"TEXT|hello"
            if packet.startswith(b"TEXT|"):
                text = packet[5:].decode("utf-8")  # remove "TEXT|" prefix
                print(f"{nickname}: {text}")
                # Add sender name and broadcast to others
                broadcast(f"TEXT|{nickname}: {text}".encode("utf-8"), client_socket)

            # Image message format: b"IMG|<nickname>|<jpeg bytes>"
            elif packet.startswith(b"IMG|"):
                print(f"{nickname} sent an image ({len(packet)} bytes).")
                # Forward the whole image packet to other clients
                broadcast(packet, client_socket)

        except (ConnectionResetError, OSError):
            print(f"{nickname} disconnected unexpectedly.")
            break

    # 5) Cleanup when the client leaves
    remove_client(client_socket)
    broadcast(f"TEXT|{nickname} left the chat.".encode("utf-8"), client_socket)
    try:
        client_socket.close()
    except Exception:
        pass


def start_server():
    """Create the server socket and accept clients forever."""
    # AF_INET = IPv4, SOCK_STREAM = TCP
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # Allows restarting the server quickly without "address already in use" error
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    # Bind = attach socket to (host, port). Listen = start waiting for clients.
    server_socket.bind((HOST, PORT))
    server_socket.listen(5)  # 5 = max waiting connections in queue
    print(f"Server listening on {HOST}:{PORT}")

    try:
        while True:
            # accept() waits until a client connects, then returns a new socket for them
            client_socket, addr = server_socket.accept()
            print(f"New connection from {addr}")

            # Create a new thread so this client can be handled separately
            # daemon=True means the thread closes automatically when the program exits
            thread = threading.Thread(target=handle_client, args=(client_socket,), daemon=True)
            thread.start()

    except KeyboardInterrupt:
        # Happens when you press Ctrl+C in the terminal
        print("\nServer shutting down...")
    finally:
        # Close all client connections and the server socket
        with lock:
            for client in list(clients):
                try:
                    client.close()
                except Exception:
                    pass
            clients.clear()
            nicknames.clear()
        server_socket.close()


# This makes start_server() run only when we execute: python server.py
if __name__ == "__main__":
    start_server()
