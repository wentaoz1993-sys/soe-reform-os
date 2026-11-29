"""python -m backend

Binds all interfaces so a phone on the same LAN can open the app.
This is not public-internet hosting: do not port-forward this port.
"""

import os

import uvicorn


def main() -> None:
    host = os.environ.get("LVZHI_HOST", "0.0.0.0")
    port = int(os.environ.get("LVZHI_PORT", "8787"))
    print(f"履职台  本机 http://127.0.0.1:{port}")
    if host == "0.0.0.0":
        print(f"局域网也监听 0.0.0.0:{port}。手机用这台电脑的局域网地址打开。不要把端口映射到公网。")
    uvicorn.run("backend.app.main:app", host=host, port=port, factory=False)


if __name__ == "__main__":
    main()
