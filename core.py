import hashlib, os, socket, struct, threading, time
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PORT = 5800
ABC = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

def new_code():
    return "".join(ABC[b % 32] for b in os.urandom(10))

def read(s, n):
    data = b""
    while len(data) < n:
        part = s.recv(n - len(data))
        if not part:
            raise ConnectionError("Other device is offline")
        data += part
    return data

class Link:
    """Encrypted link through the relay. role: b'H' shares, b'V' views."""
    def __init__(self, relay, code, role):
        key = hashlib.pbkdf2_hmac("sha256", code.strip().upper().encode(), b"rc-v1", 200_000)
        self.aes, self.role, self.lock = AESGCM(key), role, threading.Lock()
        self.s = socket.create_connection((relay.strip(), PORT), timeout=10)
        self.s.sendall(role + hashlib.sha256(key).digest())
        self.s.settimeout(None if role == b"H" else 10)
        read(self.s, 2)  # relay says both sides are present
        self.s.settimeout(12)
        threading.Thread(target=self._ping, daemon=True).start()

    def send(self, kind, data=b""):
        nonce = os.urandom(12)
        blob = nonce + self.aes.encrypt(nonce, kind + data, self.role)
        with self.lock:
            self.s.sendall(struct.pack("!I", len(blob)) + blob)

    def recv(self):
        n = struct.unpack("!I", read(self.s, 4))[0]
        if n > 8_000_000:
            raise ConnectionError("Bad data")
        blob = read(self.s, n)
        other = b"V" if self.role == b"H" else b"H"
        msg = self.aes.decrypt(blob[:12], blob[12:], other)
        return msg[:1], msg[1:]

    def _ping(self):
        try:
            while True:
                self.send(b"P")
                time.sleep(3)
        except OSError:
            pass

    def close(self):
        try:
            self.s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.s.close()
