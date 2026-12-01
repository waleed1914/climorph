"""Copy the UI + controller to the Pi and restart the wall service.

  python pi/deploy.py                    (Pi address, user, password from .env)
  python pi/deploy.py --host <PI_IP> --user <PI_USER>

Needs: pip install paramiko
"""
import argparse
import getpass
import os

import paramiko

import climorph_env as env

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FILES = [  # local path -> path under ~/climorph on the Pi
    ("climorph-circle.html", "climorph-circle.html"),
    ("pi/engine.py", "pi/engine.py"),
    ("pi/climorph.py", "pi/climorph.py"),
    ("pi/link.py", "pi/link.py"),
    ("pi/nodecmd.py", "pi/nodecmd.py"),
    ("pi/deploy.py", "pi/deploy.py"),
    ("pi/fw/climorph_node.bin", "pi/fw/climorph_node.bin"),   # served for OTA node updates
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=env.PI_HOST)
    ap.add_argument("--user", default=env.PI_USER)
    a = ap.parse_args()
    env.need(a.host, "CLIMORPH_PI_HOST", "--host")
    env.need(a.user, "CLIMORPH_PI_USER", "--user")
    pw = env.PI_PW or getpass.getpass(f"password for {a.user}@{a.host}: ")

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(a.host, username=a.user, password=pw, timeout=10)
    sftp = ssh.open_sftp()
    home = sftp.normalize(".")
    for local, remote in FILES:
        dst = f"{home}/climorph/{remote}"
        sftp.put(os.path.join(ROOT, local), dst)
        print("copied", local)
    sftp.close()

    _, out, err = ssh.exec_command("sudo -S systemctl restart climorph && sleep 2 && systemctl is-active climorph", get_pty=True)
    out.channel.sendall((pw + "\n").encode())
    print(out.read().decode(errors="replace").replace(pw, "***").strip())
    ssh.close()
    print("done. First time only: the Pi screen still shows the OLD page - reboot the Pi once (sudo reboot).")
    print("After that, every screen reloads by itself when the UI file changes.")


if __name__ == "__main__":
    main()
