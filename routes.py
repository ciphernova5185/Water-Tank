import time
import os
import json
from aiohttp import web
import water_logic

DIST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist")
SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "settings.json")

last_heartbeat = 0
HEARTBEAT_TIMEOUT = 6

DEFAULT_SETTINGS = {
    "motorOn": False,
    "autoMode": True,
    "triggerLevel": 60,
    "buzzerEnabled": False,
    "buzzerIntensity": 50,
    "bypass": False,
    "timerEnabled": False,
    "timerValue": 10
}


def load_settings():
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r") as f:
            return json.load(f)
    return DEFAULT_SETTINGS.copy()


def save_settings(settings):
    os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
    with open(SETTINGS_FILE, "w") as f:
        json.dump(settings, f, indent=2)


async def handle_data(request):
    global last_heartbeat
    connected = (time.time() - last_heartbeat) < HEARTBEAT_TIMEOUT
    if not connected:
        return web.json_response({"connected": False, "pins": {}, "level": 0, "malfunction": False, "timer": water_logic.get_timer_state(), "lastMotorOn": water_logic.last_motor_on_time})
    return web.json_response({"connected": True, **water_logic.confirmed_data, "timer": water_logic.get_timer_state(), "lastMotorOn": water_logic.last_motor_on_time})


async def handle_post(request):
    global last_heartbeat
    last_heartbeat = time.time()
    raw = await request.json()
    water_logic.debounce_reading((raw.get("D5", 0), raw.get("D6", 0), raw.get("D4", 0)))
    rssi = raw.get("rssi", None)
    if rssi is not None:
        water_logic.confirmed_data["rssi"] = rssi
    settings = load_settings()
    changed = water_logic.apply_control_logic(settings)
    if changed:
        save_settings(settings)
    return web.json_response({"ok": True})


async def handle_get_settings(request):
    return web.json_response(load_settings())


async def handle_post_settings(request):
    settings = await request.json()
    save_settings(settings)
    water_logic.apply_control_logic(settings)
    return web.json_response({"ok": True})


async def handle_index(request):
    return web.FileResponse(os.path.join(DIST_DIR, "index.html"))


async def handle_cpu_temp(request):
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
            temp = int(f.read().strip()) / 1000
        return web.json_response({"temp": round(temp, 1)})
    except Exception:
        return web.json_response({"temp": 0})
