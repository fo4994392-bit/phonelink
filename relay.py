import socket, threading
waiting, lock = {}, threading.Lock()

def pipe(a, b):
    try:
        while data := a.recv(65536):
            b.sendall(data)
    except OSError:
        pass
    for s in (a, b):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass

def handle(c):
    try:
        c.settimeout(10)
        hello = c.recv(33, socket.MSG_WAITALL)
        c.settimeout(None)
        role, room = hello[:1], hello[1:]
        if len(room) != 32: return c.close()
        with lock:
            if role == b"H":
                old = waiting.pop(room, None)
                if old: old.close()
                waiting[room] = c
                return
            host = waiting.pop(room, None)
        if not host: return c.close()
        host.sendall(b"GO"); c.sendall(b"GO")
        threading.Thread(target=pipe, args=(host, c), daemon=True).start()
        pipe(c, host)
    except OSError:
        c.close()

srv = socket.create_server(("0.0.0.0", 5800))
print("Relay running on port 5800")
while True:
    threading.Thread(target=handle, args=(srv.accept()[0],), daemon=True).start()
