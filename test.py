#!/usr/bin/env python3
"""Script de test rapide : vérifie que le backend répond et qu'aria2c est dispo."""
import subprocess, sys, urllib.request, json

def check(cmd):
    try:
        subprocess.run(cmd, capture_output=True, check=True, timeout=5)
        return True
    except Exception:
        return False

print("== Test VideoDownloader ==")
print(f"aria2c installé: {check(['aria2c', '--version'])}")
print(f"python3: {sys.version.split()[0]}")

# Vérifier que le backend est joignable
try:
    with urllib.request.urlopen("http://localhost:8080/api/version", timeout=3) as r:
        data = json.loads(r.read())
    print(f"Backend joignable: {data}")
except Exception as e:
    print(f"Backend non joignable: {e}")
    print("Démarrez-le avec: python backend/main.py")
