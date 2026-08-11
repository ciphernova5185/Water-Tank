import gpio_control
import time
import os
import json

SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "settings.json")

def load_settings():
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r") as f:
            return json.load(f)
    return {}

def save_settings(settings):
    os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
    with open(SETTINGS_FILE, "w") as f:
        json.dump(settings, f, indent=2)

DEBOUNCE_COUNT = 3
readings_buffer = []
confirmed_data = {"pins": {"D5": 0, "D6": 0, "D4": 0}, "level": 0, "malfunction": False}

timer_state = {
    "active": False,
    "remaining": 0,
    "started_at": 0,
    "duration": 0,
    "expired_this_session": False
}

last_motor_on_time = None


def load_last_motor_on_time():
    global last_motor_on_time
    settings = load_settings()
    last_motor_on_time = settings.get("lastMotorOn", None)


def save_last_motor_on_time():
    settings = load_settings()
    settings["lastMotorOn"] = last_motor_on_time
    save_settings(settings)

load_last_motor_on_time()


def get_timer_state():
    if timer_state["active"]:
        elapsed = time.monotonic() - timer_state["started_at"]
        remaining = max(0, timer_state["duration"] - elapsed)
        timer_state["remaining"] = remaining
    return {
        "active": timer_state["active"],
        "remaining": round(timer_state["remaining"], 1),
        "duration": timer_state["duration"]
    }


def start_timer(seconds):
    timer_state["active"] = True
    timer_state["duration"] = seconds
    timer_state["started_at"] = time.monotonic()
    timer_state["remaining"] = seconds


def cancel_timer():
    timer_state["active"] = False
    timer_state["remaining"] = 0
    timer_state["expired_this_session"] = False


def emergency_stop():
    gpio_control.motor_off()
    gpio_control.buzzer_stop()
    cancel_timer()


def debounce_reading(new_reading):
    global readings_buffer, confirmed_data
    readings_buffer.append(new_reading)
    if len(readings_buffer) > DEBOUNCE_COUNT:
        readings_buffer.pop(0)
    if len(readings_buffer) == DEBOUNCE_COUNT:
        if all(r == readings_buffer[0] for r in readings_buffer):
            confirmed_data = process_water_level(*readings_buffer[0])
    return confirmed_data


def process_water_level(d5, d6, d4):
    global confirmed_data
    raw = {"D5": d5, "D6": d6, "D4": d4}
    valid = {(0, 0, 0): 0, (0, 0, 1): 30, (0, 1, 1): 60, (1, 1, 1): 100}
    state = (d5, d6, d4)
    malfunction = state not in valid
    if not malfunction:
        level = valid[state]
        confirmed_data = {"pins": raw, "level": level, "malfunction": False}
    else:
        confirmed_data = {"pins": raw, "level": confirmed_data.get("level", 0), "malfunction": True}
    return confirmed_data


def check_water_low(level, trigger_level):
    return level <= trigger_level


def apply_control_logic(settings):
    global confirmed_data
    level = confirmed_data.get("level", 0)
    malfunction = confirmed_data.get("malfunction", False)
    trigger_level = settings.get("triggerLevel", 60)
    auto_mode = settings.get("autoMode", True)
    motor_on_setting = settings.get("motorOn", False)
    buzzer_enabled = settings.get("buzzerEnabled", False)
    buzzer_intensity = settings.get("buzzerIntensity", 50)
    bypass = settings.get("bypass", False)
    timer_enabled = settings.get("timerEnabled", False)
    timer_value = settings.get("timerValue", 10)

    # Safety: during malfunction, turn everything OFF
    if malfunction:
        gpio_control.motor_off()
        gpio_control.buzzer_stop()
        cancel_timer()
        return False

    # Check if timer expired
    if timer_state["active"]:
        elapsed = time.monotonic() - timer_state["started_at"]
        if elapsed >= timer_state["duration"]:
            timer_state["active"] = False
            timer_state["remaining"] = 0
            timer_state["expired_this_session"] = True
            gpio_control.motor_off()
            gpio_control.buzzer_stop()
            settings["motorOn"] = False
            save_settings(settings)
            return True
        else:
            timer_state["remaining"] = timer_state["duration"] - elapsed

    should_motor_run = False

    if auto_mode:
        if motor_on_setting:
            should_motor_run = True
        else:
            if check_water_low(level, trigger_level):
                should_motor_run = True
    else:
        should_motor_run = motor_on_setting

    # If motor was ON and now reaching 100%, start timer instead of immediate stop
    if level >= 100 and not bypass and not timer_state["active"] and not timer_state["expired_this_session"]:
        if should_motor_run and timer_enabled:
            start_timer(timer_value)
        else:
            should_motor_run = False

    # Reset expired flag when water drops below 100%
    if level < 100:
        timer_state["expired_this_session"] = False

    if should_motor_run:
        gpio_control.motor_on()
    else:
        gpio_control.motor_off()

    should_buzzer_beep = False
    if buzzer_enabled and level < 100:
        if check_water_low(level, trigger_level):
            should_buzzer_beep = True
        elif motor_on_setting:
            should_buzzer_beep = True

    if should_buzzer_beep:
        gpio_control.buzzer_start(buzzer_intensity)
    else:
        gpio_control.buzzer_stop()

    changed = False
    if settings.get("motorOn") and not should_motor_run:
        settings["motorOn"] = False
        changed = True
    elif not settings.get("motorOn") and should_motor_run:
        settings["motorOn"] = True
        changed = True

    if changed and should_motor_run:
        global last_motor_on_time
        last_motor_on_time = time.time()
        save_last_motor_on_time()

    return changed
