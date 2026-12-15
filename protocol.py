import struct

# This file contains our "protocol" (the rules for how we send/receive data).
# Problem: TCP is a stream. If you send two messages, the receiver might get them
# together or split. So we send the SIZE first, then the actual data.
# Format: [4 bytes length][data bytes]


def recv_exact(sock, num_bytes):
    """Receive EXACTLY num_bytes from the socket.
    TCP may give us less than we asked for, so we keep reading in a loop
    until we have the full amount (or the connection closes)."""
    data = b""  # will hold all the bytes we collect
    while len(data) < num_bytes:
        # ask for the remaining bytes we still need
        chunk = sock.recv(num_bytes - len(data))
        # if recv() returns b"" it means the other side disconnected
        if not chunk:
            return None
        data += chunk
    return data


def send_packet(sock, data):
    """Send one packet = [4-byte length header] + [data].
    The header tells the receiver how many bytes to read next."""
    # "!I" means: network byte order (!), unsigned int (I) = 4 bytes
    header = struct.pack("!I", len(data))
    # sendall() makes sure ALL bytes are sent (send() might send only part)
    sock.sendall(header + data)


def recv_packet(sock):
    """Receive one full packet.
    1) Read 4 bytes to know the length.
    2) Read exactly that many bytes to get the data."""
    # Step 1: read the 4-byte header
    header = recv_exact(sock, 4)
    if header is None:
        return None  # connection closed

    # Convert the 4 header bytes into a normal Python integer
    length = struct.unpack("!I", header)[0]

    # Step 2: read the actual message/data of that length
    data = recv_exact(sock, length)
    return data
