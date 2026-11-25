"""Network canary for the installed engine (task 2.7). Run it WITH the embedded python.exe of the install:
    <install>\resources\python\python.exe -I -B canario_red.py
It opens one TCP connection to 192.0.2.1 (TEST-NET-1, RFC 5737: reserved for documentation, routed nowhere), so no real host is
ever contacted. With the "BMEdit (sin internet)" rule the Windows firewall refuses it at once with WSAEACCES (10013): exit 0.
Any other outcome (timeout, unreachable, connected) means the program is NOT blocked by a rule: exit 1."""
import socket
import sys

s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(5)
try:
    s.connect(("192.0.2.1", 443))
    print("CONECTO: el programa no esta bloqueado")
    sys.exit(1)
except OSError as e:
    code = getattr(e, "winerror", None) or e.errno
    print(f"winerror={code} {e.__class__.__name__}")
    sys.exit(0 if code == 10013 else 1)
finally:
    s.close()
